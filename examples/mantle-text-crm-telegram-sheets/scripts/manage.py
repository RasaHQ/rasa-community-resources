"""Setup, run and reminder commands. Secrets are read from stdin, never argv."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import fcntl
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))

from lib import access, envfile, reminders, session  # noqa: E402
from lib.store import TABS  # noqa: E402

ENV_FILE = PROJECT / ".env"
STDIN_NAMES = (
    "RASA_LICENSE",
    "OPENAI_API_KEY",
    "TELEGRAM_BOT_TOKEN",
    "GOOGLE_SERVICE_ACCOUNT_JSON",
    "CRM_SPREADSHEET_ID",
)
PORT = 5005


def load() -> None:
    os.environ.update(envfile.merged(ENV_FILE))


def need(*names: str) -> None:
    missing = [name for name in names if not os.environ.get(name)]
    if missing:
        sys.exit(f"Missing {', '.join(missing)}. See README.md, 'Set up'.")


def telegram_api(method: str) -> dict:
    """Errors carry no URL: the bot token is part of it."""
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}"
    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            return json.load(response)["result"]
    except Exception:
        raise SystemExit(f"Telegram {method} failed. Check the token and the network.") from None


def set_secret(name: str) -> None:
    value = sys.stdin.read().strip()
    if not value:
        sys.exit("Nothing arrived on stdin.")
    if name == "GOOGLE_SERVICE_ACCOUNT_JSON":
        try:
            info = json.loads(value)
            value = json.dumps(info, separators=(",", ":"))
            email = info["client_email"]
        except (ValueError, KeyError, TypeError):
            sys.exit("That is not a service account key file.")
        print(f"Share your spreadsheet with this address, as Editor:\n{email}")
    if name == "CRM_SPREADSHEET_ID":
        # Accept the whole address from the browser's address bar.
        match = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", value)
        value = match.group(1) if match else value
    envfile.store(ENV_FILE, name, value)
    print(f"Stored {name} in .env")


def telegram_setup() -> None:
    """Bot name, a fresh webhook secret, and the chats that may use the CRM."""
    load()
    need("TELEGRAM_BOT_TOKEN")
    envfile.store(ENV_FILE, "TELEGRAM_BOT_USERNAME", telegram_api("getMe")["username"])
    if not os.environ.get("TELEGRAM_WEBHOOK_SECRET"):
        envfile.store(ENV_FILE, "TELEGRAM_WEBHOOK_SECRET", secrets.token_urlsafe(32))
    # getUpdates is refused while a webhook is set.
    telegram_api("deleteWebhook")
    chats = {}
    for update in telegram_api("getUpdates"):
        message = update.get("message") or {}
        if message.get("chat", {}).get("type") == "private":
            chats[str(message["chat"]["id"])] = message.get("from", {}).get("first_name", "?")
    if not chats:
        sys.exit("No private message found. Send your bot any message, then run this again.")
    allowed = set(access.allowed_chat_ids())
    for chat, name in chats.items():
        if chat in allowed or input(f"Allow {name} (chat {chat}) to read and change the CRM? [y/N] ").lower() == "y":
            allowed.add(chat)
    envfile.store(ENV_FILE, "TELEGRAM_ALLOWED_CHAT_IDS", ",".join(sorted(allowed)))
    print(f"{len(allowed)} chat(s) allowed.")


def sheet_init() -> None:
    """Add missing tabs and header rows. Never overwrites a non-empty header."""
    load()
    need("GOOGLE_SERVICE_ACCOUNT_JSON", "CRM_SPREADSHEET_ID")
    store = session.sheets_store()
    service, sheet = store._service, os.environ["CRM_SPREADSHEET_ID"]
    meta = service.get_spreadsheet(sheet)
    if not meta.success:
        sys.exit("Could not open the spreadsheet. Is it shared with the service account?")
    present = {s["properties"]["title"] for s in meta.content.get("sheets", [])}
    missing = [tab for tab in TABS if tab not in present]
    if missing:
        added = service.batch_update(sheet, [{"addSheet": {"properties": {"title": t}}} for t in missing])
        if not added.success:
            sys.exit("Could not add the tabs.")
    for tab, columns in TABS.items():
        header = service.get_values(sheet, f"{tab}!1:1")
        if not header.success:
            sys.exit(f"Could not read the {tab} tab.")
        if not header.content.get("values"):
            if not service.update_values(sheet, f"{tab}!A1", [list(columns)], value_input_option="RAW").success:
                sys.exit(f"Could not write the {tab} header.")
        store.rows(tab)  # raises when an existing header differs
        print(f"{tab}: ready")


def state_dir() -> Path:
    root = os.environ.get("ZEO_ROOT")
    path = Path(root) / "state" / "larkspur-crm" if root else PROJECT / ".state"
    path.mkdir(parents=True, exist_ok=True)
    return path


def remind() -> None:
    """Send what is due, once. Safe to run from cron."""
    load()
    need("TELEGRAM_BOT_TOKEN", "GOOGLE_SERVICE_ACCOUNT_JSON", "CRM_SPREADSHEET_ID")
    from zeo_integrations.telegram.direct import TelegramClient

    async def run() -> list[tuple[str, str]]:
        async with TelegramClient(os.environ["TELEGRAM_BOT_TOKEN"]) as client:
            today = dt.datetime.now(dt.timezone.utc).date()
            return await reminders.send_due(
                session.sheets_store(), client.send_message, access.allowed_chat_ids(), today
            )

    with (state_dir() / "remind.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("Another reminder run is in progress.")
        report = asyncio.run(run())
    for followup, outcome in report:
        print(f"{followup}: {outcome}")
    if not report:
        print("Nothing due.")
    if any(outcome == "uncertain" for _, outcome in report):
        sys.exit("Check the chat for each uncertain row, then set its status to sent or open in the sheet.")


def open_tunnel(log: Path) -> tuple[subprocess.Popen, str]:
    if not shutil.which("cloudflared"):
        sys.exit("Install cloudflared, or set PUBLIC_URL to an HTTPS address that reaches port 5005.")
    with log.open("w") as handle:
        process = subprocess.Popen(
            ["cloudflared", "tunnel", "--url", f"http://127.0.0.1:{PORT}"], stdout=handle, stderr=handle
        )
    for _ in range(60):
        match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", log.read_text(errors="replace"))
        if match:
            return process, match.group(0)
        if process.poll() is not None:
            break
        time.sleep(1)
    process.terminate()
    sys.exit(f"No tunnel address; see {log}")


def run() -> None:
    load()
    need(
        "RASA_LICENSE", "OPENAI_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_BOT_USERNAME",
        "TELEGRAM_WEBHOOK_SECRET", "TELEGRAM_ALLOWED_CHAT_IDS",
        "GOOGLE_SERVICE_ACCOUNT_JSON", "CRM_SPREADSHEET_ID",
    )
    processes = []
    try:
        public = os.environ.get("PUBLIC_URL", "").rstrip("/")
        if not public:
            tunnel, public = open_tunnel(state_dir() / "tunnel.log")
            processes.append(tunnel)
        os.environ["TELEGRAM_WEBHOOK_URL"] = f"{public}/webhooks/telegram/webhook"
        # Local interface only; the tunnel is the one way in. No --enable-api.
        server = subprocess.Popen(["rasa", "run", "-i", "127.0.0.1", "-p", str(PORT)], cwd=PROJECT)
        processes.append(server)
        local = f"http://127.0.0.1:{PORT}/webhooks/telegram/set_webhook"
        for _ in range(180):
            if server.poll() is not None:
                sys.exit("Rasa stopped during start-up.")
            try:
                with urllib.request.urlopen(local, timeout=20) as response:
                    if b"successful" in response.read():
                        print("Ready. Message your bot in Telegram. Ctrl+C stops.", flush=True)
                        break
            except OSError:
                pass
            time.sleep(2)
        else:
            sys.exit("Telegram did not accept the webhook.")
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            process.terminate()


def train() -> None:
    load()
    need("RASA_LICENSE", "OPENAI_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_BOT_USERNAME", "TELEGRAM_WEBHOOK_SECRET")
    # Training reads integrations.yml; the real address is known only at run time.
    os.environ.setdefault("TELEGRAM_WEBHOOK_URL", "https://example.invalid/webhooks/telegram/webhook")
    sys.exit(subprocess.run(["rasa", "train"], cwd=PROJECT).returncode)


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("secret").add_argument("name", choices=STDIN_NAMES)
    for name in ("telegram-setup", "sheet-init", "train", "remind", "run"):
        commands.add_parser(name)
    args = parser.parse_args()
    if args.command == "secret":
        set_secret(args.name)
    else:
        {"telegram-setup": telegram_setup, "sheet-init": sheet_init, "train": train, "remind": remind, "run": run}[args.command]()


if __name__ == "__main__":
    main()
