"""Write tools. A prepare tool drafts; save_change writes after confirmation.

The draft id and summary live in skill memory that only these tools write, so
the text the engine asks the user to confirm is the change that gets saved.
"""

from __future__ import annotations

import asyncio

from rasa.mantle.tools.decorator import ToolContext, tool
from rasa.mantle.tools.result import ToolResult

from lib import crm, session
from lib.store import StoreError


async def _prepare(context: ToolContext, tab: str, values: dict, record_id: str) -> ToolResult:
    chat = session.chat_id()
    if chat is None:
        result = session.REFUSED
    else:
        try:
            result = await asyncio.to_thread(
                lambda: crm.prepare(session.sheets_store(), chat, tab, values, record_id.strip())
            )
        except StoreError as error:
            result = {"status": "unavailable", "reason": str(error)}
    if context is not None:
        context.memory.set("draft_id", result.get("draft_id", ""))
        context.memory.set("draft_summary", result.get("summary", ""))
    return ToolResult(llm_response=result)


@tool(description="Draft a new contact, or a change to one when record_id is given. Writes nothing.")
async def prepare_contact(
    record_id: str = "", name: str = "", company: str = "", email: str = "", phone: str = "",
    context: ToolContext = None,
) -> ToolResult:
    """Draft a contact.

    Args:
        record_id: Existing contact id to change; empty for a new contact.
        name: Full name.
        company: Company name.
        email: Email address.
        phone: Phone number.
    """
    return await _prepare(context, "contacts", dict(name=name, company=company, email=email, phone=phone), record_id)


@tool(description="Draft a new deal for a contact, or a change to one when record_id is given. Writes nothing.")
async def prepare_deal(
    record_id: str = "", contact_id: str = "", title: str = "", stage: str = "", amount: str = "",
    context: ToolContext = None,
) -> ToolResult:
    """Draft a deal.

    Args:
        record_id: Existing deal id to change; empty for a new deal.
        contact_id: Contact id from look_up_contact, for a new deal.
        title: Short name of the deal.
        stage: lead, qualified, proposal, won or lost.
        amount: Value as a number, without a currency symbol.
    """
    values = dict(contact_id=contact_id, title=title, stage=stage, amount=amount)
    return await _prepare(context, "deals", values, record_id)


@tool(description="Draft a new note for a contact, or a rewrite of one when record_id is given. Writes nothing.")
async def prepare_note(
    record_id: str = "", contact_id: str = "", text: str = "", context: ToolContext = None
) -> ToolResult:
    """Draft a note.

    Args:
        record_id: Existing note id to change; empty for a new note.
        contact_id: Contact id from look_up_contact, for a new note.
        text: The note.
    """
    return await _prepare(context, "notes", dict(contact_id=contact_id, text=text), record_id)


@tool(description="Draft a follow-up reminder, or change one when record_id is given. Writes nothing.")
async def prepare_followup(
    record_id: str = "", contact_id: str = "", due: str = "", text: str = "", status: str = "",
    context: ToolContext = None,
) -> ToolResult:
    """Draft a follow-up.

    Args:
        record_id: Existing follow-up id to change; empty for a new one.
        contact_id: Contact id from look_up_contact, for a new follow-up.
        due: Date as YYYY-MM-DD.
        text: What to do.
        status: done to close an existing follow-up, or open.
    """
    values = dict(contact_id=contact_id, due=due, text=text, status=status)
    return await _prepare(context, "followups", values, record_id)


@tool(description="Save the pending change by its draft_id. The engine asks the user to confirm first.")
async def save_change(draft_id: str) -> ToolResult:
    """Save a change.

    Args:
        draft_id: The draft_id from the latest prepare tool.
    """
    chat = session.chat_id()
    if chat is None:
        return ToolResult(llm_response=session.REFUSED)
    try:
        result = await asyncio.to_thread(lambda: crm.save(session.sheets_store(), chat, draft_id))
    except StoreError as error:
        result = {"status": "unavailable", "reason": f"{error}; check the sheet before trying again"}
    return ToolResult(llm_response=result)
