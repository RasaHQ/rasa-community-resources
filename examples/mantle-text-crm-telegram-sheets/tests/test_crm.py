"""Offline checks. No model, network, licence or credentials.

Run from the project directory:  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import asyncio
import datetime as dt
import fcntl
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import access, crm, reminders  # noqa: E402
from lib.store import TABS, MemoryStore, SheetsStore, StoreError  # noqa: E402

CHAT, OTHER = "1001", "2002"
TODAY = dt.date(2026, 12, 7)


def saved(store, tab, values, record_id=""):
    draft = crm.prepare(store, CHAT, tab, values, record_id)
    assert draft["status"] == "drafted", draft
    result = crm.save(store, CHAT, draft["draft_id"])
    assert result["status"] == "saved", result
    return result["id"]


class AccessTests(unittest.TestCase):
    def test_only_listed_private_telegram_chats(self):
        env = {"TELEGRAM_ALLOWED_CHAT_IDS": "1001, -5,abc"}
        self.assertEqual(access.authorize("telegram", "1001", env), "1001")
        for channel, sender in (("rest", "1001"), ("telegram", "2002"), ("telegram", "-5"), (None, "1001")):
            self.assertIsNone(access.authorize(channel, sender, env))
        self.assertIsNone(access.authorize("telegram", "1001", {}))


class SetupTests(unittest.TestCase):
    def test_only_the_private_chat_that_sent_the_code_is_offered(self):
        def update(chat, kind, text, first):
            return {"message": {"chat": {"id": chat, "type": kind}, "text": text, "from": {"first_name": first}}}

        updates = [
            update(1, "private", "hello", "Stranger"),
            update(2, "private", " a1b2c3 ", "Ada"),
            update(-3, "group", "a1b2c3", "Group"),
        ]
        self.assertEqual(access.chats_that_sent(updates, "a1b2c3"), {"2": "Ada"})


class CrmTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.ada = saved(self.store, "contacts", {"name": "Ada Okafor", "company": "Fernhill Foods"})

    def test_create_look_up_and_update_each_kind(self):
        deal = saved(self.store, "deals", {"contact_id": self.ada, "title": "Pilot", "amount": "1,200"})
        note = saved(self.store, "notes", {"contact_id": self.ada, "text": "Prefers mornings"})
        saved(self.store, "contacts", {"phone": "+44 20 7946 0000"}, self.ada)
        saved(self.store, "deals", {"stage": "Proposal"}, deal)
        saved(self.store, "notes", {"text": "Prefers afternoons"}, note)
        card = crm.contact_card(self.store, "fernhill")
        self.assertEqual(card["contact"]["phone"], "+44 20 7946 0000")
        self.assertEqual((card["deals"][0]["stage"], card["deals"][0]["amount"]), ("proposal", "1200"))
        self.assertEqual(card["notes"][0]["text"], "Prefers afternoons")

    def test_nothing_is_written_before_confirmation(self):
        crm.prepare(self.store, CHAT, "contacts", {"name": "Ben"})
        self.assertEqual(len(self.store.rows("contacts")), 1)

    def test_draft_saves_once_and_only_for_its_chat(self):
        draft = crm.prepare(self.store, CHAT, "contacts", {"name": "Ben"})
        self.assertEqual(crm.save(self.store, OTHER, draft["draft_id"])["status"], "blocked")
        self.assertEqual(crm.save(self.store, CHAT, draft["draft_id"])["status"], "saved")
        self.assertEqual(crm.save(self.store, CHAT, draft["draft_id"])["status"], "blocked")
        self.assertEqual(len(self.store.rows("contacts")), 2)

    def test_a_newer_draft_voids_the_older_one(self):
        old = crm.prepare(self.store, CHAT, "contacts", {"name": "Ben"})
        crm.prepare(self.store, CHAT, "contacts", {"name": "Benedict"})
        self.assertEqual(crm.save(self.store, CHAT, old["draft_id"])["status"], "blocked")

    def test_a_row_edited_meanwhile_is_not_overwritten(self):
        draft = crm.prepare(self.store, CHAT, "contacts", {"phone": "1"}, self.ada)
        self.store.update("contacts", {**self.store.rows("contacts")[0], "phone": "2"})
        self.assertEqual(crm.save(self.store, CHAT, draft["draft_id"])["status"], "blocked")
        self.assertEqual(self.store.rows("contacts")[0]["phone"], "2")

    def test_two_matches_are_not_guessed(self):
        saved(self.store, "contacts", {"name": "Ada Lind"})
        self.assertEqual(crm.find_contact(self.store, "ada")["status"], "ambiguous")

    def test_bad_values_are_refused(self):
        for tab, values in (
            ("deals", {"contact_id": self.ada, "title": "x", "amount": "-1"}),
            ("deals", {"contact_id": self.ada, "title": "x", "amount": "NaN"}),
            ("deals", {"contact_id": self.ada, "title": "x", "stage": "maybe"}),
            ("followups", {"contact_id": self.ada, "text": "call", "due": "Tuesday"}),
            ("notes", {"contact_id": "C-none", "text": "x"}),
        ):
            self.assertEqual(crm.prepare(self.store, CHAT, tab, values)["status"], "blocked", values)


class ReminderTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        ada = saved(self.store, "contacts", {"name": "Ada Okafor"})
        saved(self.store, "followups", {"contact_id": ada, "due": "2026-12-07", "text": "Send quote"})
        self.sent = []

    def run_once(self, error=None, allowed=frozenset({CHAT})):
        async def send(chat_id, text):
            if error:
                raise error
            self.sent.append((chat_id, text))

        return [o for _, o in asyncio.run(reminders.send_due(self.store, send, allowed, TODAY))]

    def status(self):
        return self.store.rows("followups")[0]["status"]

    def test_one_reminder_then_none(self):
        self.assertEqual(self.run_once(), ["sent"])
        self.assertEqual(self.run_once(), [])
        self.assertEqual(len(self.sent), 1)

    def test_uncertain_send_is_reported_and_not_repeated(self):
        self.assertEqual(self.run_once(error=TimeoutError()), ["uncertain"])
        self.assertEqual(self.run_once(), ["uncertain"])
        self.assertEqual(self.sent, [])

    def test_a_definite_refusal_is_retried(self):
        refused = RuntimeError()
        refused.outcome_unknown = False
        self.assertEqual(self.run_once(error=refused), ["failed"])
        self.assertEqual(self.run_once(), ["sent"])

    def test_a_removed_chat_gets_nothing(self):
        self.assertEqual(self.run_once(allowed=frozenset()), ["chat_not_allowed"])
        self.assertEqual(self.status(), "open")

    def test_a_row_left_sending_is_not_resent(self):
        self.store.update("followups", {**self.store.rows("followups")[0], "status": "sending"})
        self.assertEqual(self.run_once(), ["uncertain"])
        self.assertEqual(self.sent, [])

    def test_an_edit_made_during_the_send_is_kept(self):
        async def send(chat_id, text):
            row = self.store.rows("followups")[0]
            self.store.update("followups", {**row, "text": "Send the new quote"})

        report = asyncio.run(reminders.send_due(self.store, send, frozenset({CHAT}), TODAY))
        self.assertEqual([o for _, o in report], ["row_changed"])
        self.assertEqual(self.store.rows("followups")[0]["text"], "Send the new quote")
        self.assertEqual(self.run_once(), ["uncertain"])
        self.assertEqual(self.sent, [])


class FakeSheets:
    """The three GoogleSheetsService calls the store uses."""

    def __init__(self, lose_append_response=False, refuse_append=False):
        self.tabs = {tab: [list(columns)] for tab, columns in TABS.items()}
        self.options = []
        self.appends = 0
        self.lose, self.refuse = lose_append_response, refuse_append

    def get_values(self, _id, a1):
        return SimpleNamespace(success=True, content={"values": [list(r) for r in self.tabs[a1.split("!")[0]]]})

    def append_values(self, _id, a1, values, value_input_option):
        self.options.append(value_input_option)
        self.appends += 1
        if not self.refuse:
            self.tabs[a1.split("!")[0]].extend(values)
        return SimpleNamespace(success=not (self.lose or self.refuse), content={})

    def update_values(self, _id, a1, values, value_input_option):
        self.options.append(value_input_option)
        tab, cells = a1.split("!")
        self.tabs[tab][int(cells.split(":")[0][1:]) - 1] = values[0]
        return SimpleNamespace(success=True, content={})


class SheetsStoreTests(unittest.TestCase):
    def test_formulas_are_written_raw_and_read_back_as_text(self):
        service = FakeSheets()
        store = SheetsStore(service, "sheet")
        contact = saved(store, "contacts", {"name": "=1+1"})
        saved(store, "contacts", {"company": "Fernhill"}, contact)
        self.assertEqual(store.rows("contacts")[0]["name"], "=1+1")
        self.assertEqual(service.options, ["RAW", "RAW"])

    def test_a_change_is_checked_and_written_under_the_shared_lock(self):
        held = []

        class Probed(FakeSheets):
            def update_values(self, *args, **kwargs):
                with open(lock_path, "w") as other:
                    try:
                        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        held.append(False)
                    except BlockingIOError:
                        held.append(True)
                return super().update_values(*args, **kwargs)

        with tempfile.TemporaryDirectory() as directory:
            lock_path = Path(directory) / "write.lock"
            store = SheetsStore(Probed(), "sheet", lock_path=lock_path)
            contact = saved(store, "contacts", {"name": "Ben"})
            before = store.rows("contacts")[0]
            saved(store, "contacts", {"company": "Fernhill"}, contact)
            self.assertFalse(store.replace("contacts", before, {**before, "company": "Other"}))
        self.assertEqual(held, [True])

    def test_a_lost_append_response_does_not_add_twice(self):
        service = FakeSheets(lose_append_response=True)
        saved(SheetsStore(service, "sheet"), "contacts", {"name": "Ben"})
        self.assertEqual((service.appends, len(service.tabs["contacts"])), (1, 2))

    def test_a_failed_append_is_an_error(self):
        with self.assertRaises(StoreError):
            saved(SheetsStore(FakeSheets(refuse_append=True), "sheet"), "contacts", {"name": "Ben"})


if __name__ == "__main__":
    unittest.main()
