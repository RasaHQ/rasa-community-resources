"""Send due follow-ups once. An uncertain send is reported, never repeated.

Each row is marked ``sending`` before the message goes out. If the process
dies, or Telegram's answer is lost, the row becomes ``uncertain`` and a person
decides what to do.
"""

from __future__ import annotations

import datetime as dt

from lib.crm import now


async def send_due(store, send, allowed: frozenset[str], today: dt.date) -> list[tuple[str, str]]:
    """``send(chat_id, text)`` raises on failure. Returns (id, outcome) pairs.

    An exception with ``outcome_unknown = False`` means Telegram did not take
    the message, so the row stays open for the next run. Anything else is
    uncertain.
    """
    names = {c["id"]: c["name"] for c in store.rows("contacts")}
    report: list[tuple[str, str]] = []

    def mark(row: dict[str, str], status: str) -> None:
        store.update("followups", {**row, "status": status, "updated_at": now()})

    for row in store.rows("followups"):
        if row["status"] == "sending":
            mark(row, "uncertain")
        if row["status"] in ("sending", "uncertain"):
            report.append((row["id"], "uncertain"))
            continue
        if row["status"] != "open" or not row["due"] or row["due"] > today.isoformat():
            continue
        if row["chat_id"] not in allowed:
            report.append((row["id"], "chat_not_allowed"))
            continue
        mark(row, "sending")
        text = f"Follow up with {names.get(row['contact_id'], 'a contact')} (due {row['due']}): {row['text']}"
        try:
            await send(int(row["chat_id"]), text)
        except Exception as error:
            if getattr(error, "outcome_unknown", True):
                mark(row, "uncertain")
                report.append((row["id"], "uncertain"))
            else:
                mark(row, "open")
                report.append((row["id"], "failed"))
            continue
        mark(row, "sent")
        report.append((row["id"], "sent"))
    return report
