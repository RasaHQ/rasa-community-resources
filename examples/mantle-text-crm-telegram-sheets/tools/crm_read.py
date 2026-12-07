"""Read tools, shared by both skills. The chat is checked here, not in the prompt."""

from __future__ import annotations

import asyncio
import datetime as dt

from rasa.mantle.tools.decorator import tool
from rasa.mantle.tools.result import ToolResult

from lib import crm, session
from lib.store import StoreError


async def _read(function, *args) -> ToolResult:
    try:
        result = await asyncio.to_thread(lambda: function(session.sheets_store(), *args))
    except StoreError as error:
        result = {"status": "unavailable", "reason": str(error)}
    return ToolResult(llm_response=result)


@tool(description="Look up one contact with their deals, notes and follow-ups. Returns candidates when several match.")
async def look_up_contact(query: str) -> ToolResult:
    """Look up a contact.

    Args:
        query: A name, company, email address or contact id, as the user gave it.
    """
    if session.chat_id() is None:
        return ToolResult(llm_response=session.REFUSED)
    return await _read(crm.contact_card, query)


@tool(description="List this user's follow-ups that are due today or overdue.")
async def list_due_followups() -> ToolResult:
    chat = session.chat_id()
    if chat is None:
        return ToolResult(llm_response=session.REFUSED)
    return await _read(crm.due_followups, chat, dt.datetime.now(dt.timezone.utc).date())
