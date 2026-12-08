"""The real zeo-integrations clients, with Google and Telegram faked underneath.

Needs the project environment; skipped under a bare python3. No network.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import fcntl
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "scripts"))

from lib import crm, reminders, session  # noqa: E402
from lib.store import TABS, MemoryStore, SheetsStore  # noqa: E402

try:
    import httpx
    from google.auth.credentials import AnonymousCredentials
    from zeo_integrations.google.sheets import GoogleSheetsService
    from zeo_integrations.telegram.direct import TelegramClient

    import manage
except ImportError:
    GoogleSheetsService = None


class Call:
    def __init__(self, action):
        self.execute = action


class GoogleApi:
    """The googleapiclient resource: spreadsheets() and spreadsheets().values()."""

    def __init__(self):
        self.tabs = {"Sheet1": []}
        self.options = []

    def spreadsheets(self):
        api = self

        class Values:
            def get(self, spreadsheetId, range):
                tab, cells = range.split("!")
                rows = api.tabs[tab][:1] if cells == "1:1" else api.tabs[tab]
                return Call(lambda: {"values": [list(r) for r in rows]} if rows else {})

            def update(self, spreadsheetId, range, body, valueInputOption):
                api.options.append(valueInputOption)
                tab, cells = range.split("!")
                number = int(cells.split(":")[0][1:])

                def write():
                    api.tabs[tab][number - 1 : number] = body["values"]
                    return {}

                return Call(write)

            def append(self, spreadsheetId, range, body, valueInputOption):
                api.options.append(valueInputOption)
                tab = range.split("!")[0]
                return Call(lambda: api.tabs[tab].extend(body["values"]) or {})

        class Spreadsheets:
            def values(self):
                return Values()

            def get(self, spreadsheetId, **_):
                return Call(lambda: {"sheets": [{"properties": {"title": t}} for t in api.tabs]})

            def batchUpdate(self, spreadsheetId, body):
                def add():
                    for request in body["requests"]:
                        api.tabs[request["addSheet"]["properties"]["title"]] = []
                    return {}

                return Call(add)

        return Spreadsheets()


@unittest.skipIf(GoogleSheetsService is None, "needs the project environment")
class SheetsConnectorTests(unittest.TestCase):
    def test_sheet_init_then_create_and_update(self):
        service = GoogleSheetsService.from_credentials(AnonymousCredentials())
        api = service.sheets_service = GoogleApi()
        store = SheetsStore(service, "sheet")
        env = {"GOOGLE_SERVICE_ACCOUNT_JSON": "{}", "CRM_SPREADSHEET_ID": "sheet"}
        with mock.patch.dict(os.environ, env), mock.patch.object(session, "sheets_store", lambda: store):
            with mock.patch.object(manage, "load", lambda: None), contextlib.redirect_stdout(io.StringIO()):
                manage.sheet_init()
                manage.sheet_init()  # a second run changes nothing
        for tab, columns in TABS.items():
            self.assertEqual(api.tabs[tab], [list(columns)])
        draft = crm.prepare(store, "1001", "contacts", {"name": "=1+1"})
        contact = crm.save(store, "1001", draft["draft_id"])["id"]
        draft = crm.prepare(store, "1001", "contacts", {"company": "Fernhill"}, contact)
        self.assertEqual(crm.save(store, "1001", draft["draft_id"])["status"], "saved")
        self.assertEqual(store.rows("contacts")[0]["name"], "=1+1")
        self.assertEqual(store.rows("contacts")[0]["company"], "Fernhill")
        self.assertEqual(set(api.options), {"RAW"})

    def test_the_store_the_agent_builds_writes_under_the_lock_in_a_private_folder(self):
        service = GoogleSheetsService.from_credentials(AnonymousCredentials())
        api = service.sheets_service = GoogleApi()
        api.tabs = {tab: [list(columns)] for tab, columns in TABS.items()}
        held = []
        write = service.update_values

        def probed(*args, **kwargs):
            with open(state / "write.lock", "w") as other:
                try:
                    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    held.append(False)
                except BlockingIOError:
                    held.append(True)
            return write(*args, **kwargs)

        service.update_values = probed
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state"
            env = {"GOOGLE_SERVICE_ACCOUNT_JSON": "{}", "CRM_SPREADSHEET_ID": "sheet", "CRM_STATE_DIR": str(state)}
            with mock.patch.dict(os.environ, env), mock.patch(
                "google.oauth2.service_account.Credentials.from_service_account_info"
            ), mock.patch.object(GoogleSheetsService, "from_credentials", return_value=service):
                store = session.sheets_store()
            self.assertTrue(state.is_dir())
            draft = crm.prepare(store, "1001", "contacts", {"name": "Ben"})
            contact = crm.save(store, "1001", draft["draft_id"])["id"]
            draft = crm.prepare(store, "1001", "contacts", {"company": "Fernhill"}, contact)
            self.assertEqual(crm.save(store, "1001", draft["draft_id"])["status"], "saved")
            self.assertEqual(state.stat().st_mode & 0o077, 0)
        self.assertEqual(held, [True])


@unittest.skipIf(GoogleSheetsService is None, "needs the project environment")
class TelegramConnectorTests(unittest.TestCase):
    def outcome(self, handler):
        store = MemoryStore()
        store.append("contacts", {"id": "C-1", "name": "Ada"})
        store.append(
            "followups",
            {"id": "F-1", "contact_id": "C-1", "due": "2026-12-07", "text": "Call", "chat_id": "1001", "status": "open"},
        )

        async def run():
            async with TelegramClient("1" * 8 + ":" + "x" * 35, transport=httpx.MockTransport(handler)) as client:
                return await reminders.send_due(store, client.send_message, frozenset({"1001"}), dt.date(2026, 12, 7))

        report = asyncio.run(run())
        return report[0][1], store.rows("followups")[0]["status"]

    def test_accepted(self):
        message = {"message_id": 7, "date": 1, "chat": {"id": 1001, "type": "private"}, "text": "x"}
        self.assertEqual(self.outcome(lambda r: httpx.Response(200, json={"ok": True, "result": message})), ("sent", "sent"))

    def test_refused_by_telegram_stays_open(self):
        body = {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
        self.assertEqual(self.outcome(lambda r: httpx.Response(403, json=body)), ("failed", "open"))

    def test_lost_response_is_uncertain(self):
        def lost(request):
            raise httpx.ReadTimeout("lost", request=request)

        self.assertEqual(self.outcome(lost), ("uncertain", "uncertain"))

    def test_server_error_is_not_resent(self):
        self.assertEqual(self.outcome(lambda r: httpx.Response(500, text="oops")), ("uncertain", "uncertain"))


if __name__ == "__main__":
    unittest.main()
