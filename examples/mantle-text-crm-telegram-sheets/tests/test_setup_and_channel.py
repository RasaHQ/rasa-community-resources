"""The .env writer, the single enabled channel and the webhook secret."""

from __future__ import annotations

import asyncio
import re
import socket
import stat
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from lib import envfile  # noqa: E402

try:
    from rasa.core.channels.telegram import TelegramInput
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
        self.assertEqual(re.findall(r"^  ([A-Za-z_.]+):", block, re.M), ["telegram"])

    @unittest.skipIf(TelegramInput is None, "needs the project environment")
    def test_webhook_refuses_a_missing_or_wrong_secret(self):
        import httpx
        from sanic import Sanic

        async def never(_message):
            raise AssertionError("the message reached the agent")

        channel = TelegramInput.from_credentials(
            {"access_token": "1:test", "verify": "bot", "webhook_url": "https://x.invalid", "secret_token": "right"}
        )
        app = Sanic("crm_webhook_test")
        app.blueprint(channel.blueprint(never), url_prefix="/webhooks/telegram")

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
                    return [
                        (await client.post(url, headers=headers, json={})).status_code
                        for headers in ({}, {"X-Telegram-Bot-Api-Secret-Token": "wrong"})
                    ]
            finally:
                server.close()
                await server.wait_closed()

        self.assertEqual(asyncio.run(statuses()), [403, 403])


if __name__ == "__main__":
    unittest.main()
