"""CRM rules. No model, network or Rasa imports, so tests run on bare Python.

A change is prepared first and saved only after the user confirms the summary.
The draft remembers the row it was based on, so a row edited in the meantime
is not overwritten.
"""

from __future__ import annotations

import datetime as dt
import secrets
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional

STAGES = ("lead", "qualified", "proposal", "won", "lost")
FOLLOWUP_STATUSES = ("open", "done")
MAX_TEXT = 500
PREFIX = {"contacts": "C", "deals": "D", "notes": "N", "followups": "F"}
REQUIRED = {
    "contacts": ("name",),
    "deals": ("contact_id", "title"),
    "notes": ("contact_id", "text"),
    "followups": ("contact_id", "due", "text"),
}
EDITABLE = {
    "contacts": ("name", "company", "email", "phone"),
    "deals": ("title", "stage", "amount"),
    "notes": ("text",),
    "followups": ("due", "text", "status"),
}


@dataclass(frozen=True)
class Draft:
    draft_id: str
    tab: str
    row: dict[str, str]
    before: Optional[dict[str, str]]  # None for a new row
    summary: str


# One pending change per chat. A new draft replaces the old one.
_drafts: dict[str, Draft] = {}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _blocked(reason: str, **extra) -> dict:
    return {"status": "blocked", "reason": reason, **extra}


def _brief(contact: dict[str, str]) -> dict[str, str]:
    return {key: contact[key] for key in ("id", "name", "company", "email")}


def find_contact(store, query: str) -> dict:
    """Exactly one contact, or the candidates to ask the user about."""
    wanted = " ".join(query.split()).casefold()
    if not wanted:
        return _blocked("say who you mean")
    contacts = store.rows("contacts")
    matches = [c for c in contacts if c["id"].casefold() == wanted] or [
        c for c in contacts if any(wanted in c[k].casefold() for k in ("name", "company", "email"))
    ]
    if not matches:
        return {"status": "not_found"}
    if len(matches) > 1:
        return {"status": "ambiguous", "candidates": [_brief(c) for c in matches[:5]]}
    return {"status": "found", "contact": dict(matches[0])}


def contact_card(store, query: str) -> dict:
    result = find_contact(store, query)
    if result["status"] != "found":
        return result
    contact_id = result["contact"]["id"]
    result["today"] = dt.datetime.now(dt.timezone.utc).date().isoformat()
    for tab in ("deals", "notes", "followups"):
        result[tab] = [
            {k: v for k, v in row.items() if k != "chat_id"}
            for row in store.rows(tab)
            if row["contact_id"] == contact_id
        ]
    return result


def due_followups(store, chat_id: str, today: dt.date) -> dict:
    names = {c["id"]: c["name"] for c in store.rows("contacts")}
    due = [
        {"id": f["id"], "contact": names.get(f["contact_id"], "unknown"), "due": f["due"], "text": f["text"], "status": f["status"]}
        for f in store.rows("followups")
        if f["chat_id"] == chat_id and f["status"] != "done" and f["due"] <= today.isoformat()
    ]
    return {"status": "ok", "followups": due}


def _clean(field: str, value: str) -> str:
    value = value.strip()
    if len(value) > MAX_TEXT:
        raise ValueError(f"{field} is longer than {MAX_TEXT} characters")
    if field == "stage":
        value = value.lower()
        if value not in STAGES:
            raise ValueError(f"stage must be one of {', '.join(STAGES)}")
    if field == "status" and value not in FOLLOWUP_STATUSES:
        raise ValueError("a follow-up can be set to open or done")
    if field == "due":
        try:
            value = dt.date.fromisoformat(value).isoformat()
        except ValueError:
            raise ValueError("the due date must be YYYY-MM-DD") from None
    if field == "amount" and value:
        try:
            amount = Decimal(value.replace(",", ""))
        except InvalidOperation:
            raise ValueError("the amount must be a number") from None
        if not amount.is_finite() or amount < 0:
            raise ValueError("the amount must be zero or more")
        value = str(amount)
    return value


def prepare(store, chat_id: str, tab: str, values: dict[str, str], record_id: str = "") -> dict:
    """Draft a new row, or a change to ``record_id``. Writes nothing."""
    _drafts.pop(chat_id, None)
    allowed = EDITABLE[tab] + (() if record_id else ("contact_id",) if tab != "contacts" else ())
    try:
        given = {k: _clean(k, v) for k, v in values.items() if k in allowed and v.strip()}
    except ValueError as error:
        return _blocked(str(error))
    if record_id:
        before = next((r for r in store.rows(tab) if r["id"] == record_id), None)
        if before is None:
            return _blocked("no record with that id")
        changes = {k: v for k, v in given.items() if before[k] != v}
        if not changes:
            return _blocked("nothing would change")
        row = {**before, **changes, "updated_at": now()}
        if tab == "followups":
            row["chat_id"] = chat_id
            if "due" in changes and "status" not in changes:
                row["status"] = "open"  # a new date asks for a new reminder
        what = "; ".join(f"{k}: '{before[k]}' -> '{v}'" for k, v in changes.items())
        summary = f"Change {record_id} ({what})"
    else:
        before = None
        missing = [k for k in REQUIRED[tab] if not given.get(k)]
        if missing:
            return _blocked(f"missing {', '.join(missing)}")
        names = {c["id"]: c["name"] for c in store.rows("contacts")}
        if tab != "contacts" and given["contact_id"] not in names:
            return _blocked("no contact with that id")
        row = {**given, "id": f"{PREFIX[tab]}-{secrets.token_hex(4)}", "updated_at": now()}
        if tab == "deals":
            row.setdefault("stage", "lead")
        if tab == "followups":
            row.update(chat_id=chat_id, status="open")
        what = "; ".join(f"{k}: '{row[k]}'" for k in EDITABLE[tab] if row.get(k))
        owner = f" for {names[row['contact_id']]}" if tab != "contacts" else ""
        summary = f"Add {tab[:-1]}{owner} ({what})"
    draft = Draft(f"DR-{secrets.token_hex(4)}", tab, row, before, summary)
    _drafts[chat_id] = draft
    return {"status": "drafted", "draft_id": draft.draft_id, "summary": draft.summary}


def save(store, chat_id: str, draft_id: str) -> dict:
    """Write the confirmed draft once."""
    draft = _drafts.get(chat_id)
    if draft is None or draft.draft_id != draft_id:
        return _blocked("that change is no longer pending; prepare it again")
    del _drafts[chat_id]
    if draft.before is None:
        store.append(draft.tab, draft.row)
    else:
        current = next((r for r in store.rows(draft.tab) if r["id"] == draft.row["id"]), None)
        if current != draft.before:
            return _blocked("the record changed after you saw it; nothing was written")
        store.update(draft.tab, draft.row)
    return {"status": "saved", "id": draft.row["id"], "summary": draft.summary}
