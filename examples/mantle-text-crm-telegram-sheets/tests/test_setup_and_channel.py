"""The .env writer, the single enabled channel and the webhook secret."""

from __future__ import annotations

import asyncio
import os
import re
import socket
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from lib import envfile, session  # noqa: E402

try:
    from lib.telegram_channel import AllowlistedTelegramInput as TelegramInput
except ImportError:  # bare python3
    TelegramInput = None


class EnvFileTests(unittest.TestCase):
    def test_values_are_literal_private_and_environment_wins(self):
        with tempfile.TemporaryDirectory(dir=PROJECT) as folder:
            path = Path(folder) / ".env"
            envfile.store(path, "A", 'k="v" # $x \\n')
            envfile.store(path, "B", "file")
            envfile.store(path, "B", "newer")
            self.assertEqual(envfile.read(path), {"A": 'k="v" # $x \\n', "B": "newer"})
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(envfile.merged(path, {"B": "environment"})["B"], "environment")
            with self.assertRaises(ValueError):
                envfile.store(path, "C", "one\nD=two")


class ChannelTests(unittest.TestCase):
    def test_telegram_is_the_only_channel(self):
        text = (PROJECT / "integrations.yml").read_text()
        block = text.split("\nchannels:\n", 1)[1]
        self.assertEqual(re.findall(r"^  ([A-Za-z_.]+):", block, re.M), ["lib.telegram_channel.AllowlistedTelegramInput"])

    @unittest.skipIf(TelegramInput is None, "needs the project environment")
    def test_webhook_checks_the_secret_and_the_allowlist(self):
        import httpx
        from sanic import Sanic

        reached = []

        async def agent(message):
            reached.append(message.sender_id)

        channel = TelegramInput.from_credentials(
            {"access_token": "1:test", "verify": "bot", "webhook_url": "https://x.invalid", "secret_token": "right"}
        )
        channel._verified_bot_username = "bot"  # no getMe call in the test
        app = Sanic("crm_webhook_test")
        app.blueprint(channel.blueprint(agent), url_prefix="/webhooks/telegram")

        async def statuses():
            # A real server on a free loopback port.
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            server = await app.create_server(host="127.0.0.1", port=port, return_asyncio_server=True)
            await server.startup()
            await server.start_serving()
            url = f"http://127.0.0.1:{port}/webhooks/telegram/webhook"
            try:
                async with httpx.AsyncClient(trust_env=False) as client:
                    codes = [
                        (await client.post(url, headers=headers, json={})).status_code
                        for headers in ({}, {"X-Telegram-Bot-Api-Secret-Token": "wrong"})
                    ]
                    for chat in (2002, 1001):
                        update = {
                            "update_id": chat,
                            "message": {
                                "message_id": 1,
                                "date": 1,
                                "chat": {"id": chat, "type": "private"},
                                "text": "hello",
                            },
                        }
                        right = {"X-Telegram-Bot-Api-Secret-Token": "right"}
                        codes.append((await client.post(url, headers=right, json=update)).status_code)
                    return codes
            finally:
                server.close()
                await server.wait_closed()

        with mock.patch.dict(os.environ, {"TELEGRAM_ALLOWED_CHAT_IDS": "1001"}):
            self.assertEqual(asyncio.run(statuses()), [403, 403, 200, 200])
        self.assertEqual(reached, ["1001"])

    @unittest.skipIf(TelegramInput is None, "needs the project environment")
    def test_an_allowed_telegram_turn_can_use_the_tools(self):
        """The tools ask the live turn for its channel name and sender."""
        channel = TelegramInput.from_credentials(
            {"access_token": "1" * 8 + ":" + "x" * 35, "verify": "bot", "secret_token": "right"}
        )

        async def replies():
            return channel.get_output_channel()

        output = asyncio.run(replies())
        turn = SimpleNamespace(output_channel=output, sender_id="1001")
        with mock.patch.dict(os.environ, {"TELEGRAM_ALLOWED_CHAT_IDS": "1001"}):
            with mock.patch("rasa.mantle.orchestration.turn_context.current_turn_context", lambda: turn):
                self.assertEqual(session.chat_id(), "1001")
            self.assertIsNone(session.chat_id())  # outside a turn


if __name__ == "__main__":
    unittest.main()
