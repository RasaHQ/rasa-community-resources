"""Who may use the CRM. Fails closed: no allowlist means nobody."""

from __future__ import annotations

import os
from typing import Mapping, Optional


def allowed_chat_ids(env: Optional[Mapping[str, str]] = None) -> frozenset[str]:
    """Private-chat ids from TELEGRAM_ALLOWED_CHAT_IDS, comma separated.

    Group chats have negative ids. They are dropped, because allowing a group
    would let every member read the CRM.
    """
    raw = (os.environ if env is None else env).get("TELEGRAM_ALLOWED_CHAT_IDS", "")
    return frozenset(
        part.strip() for part in raw.split(",") if part.strip().isascii() and part.strip().isdigit()
    )


def authorize(channel: Optional[str], sender_id: Optional[str], env: Optional[Mapping[str, str]] = None) -> Optional[str]:
    """The chat id when this turn may use the CRM, otherwise None.

    Only the Telegram channel counts: it checks Telegram's webhook secret, so
    the sender id is the chat Telegram reported. Other channels let the caller
    choose the sender id.
    """
    if channel != "telegram" or sender_id not in allowed_chat_ids(env):
        return None
    return sender_id
