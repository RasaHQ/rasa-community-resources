"""Glue between a Mantle turn and the CRM. Imports Rasa only when called."""

from __future__ import annotations

import json
import os
from typing import Optional

from lib import access
from lib.store import SheetsStore, state_dir

REFUSED = {"status": "blocked", "reason": "this chat is not allowed to use the CRM"}


def chat_id() -> Optional[str]:
    """The allowed Telegram chat for this turn, or None."""
    try:
        from rasa.mantle.orchestration.turn_context import current_turn_context

        turn = current_turn_context()
        return access.authorize(turn.output_channel.name(), turn.sender_id)
    except Exception:
        return None


def sheets_store() -> SheetsStore:
    """Built per call from the environment; credentials stay in memory."""
    from google.oauth2 import service_account
    from zeo_integrations.google.sheets import GoogleSheetsService

    info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
    credentials = service_account.Credentials.from_service_account_info(info, scopes=GoogleSheetsService.SCOPES)
    return SheetsStore(
        GoogleSheetsService.from_credentials(credentials),
        os.environ["CRM_SPREADSHEET_ID"],
        lock_path=state_dir() / "write.lock",
    )
