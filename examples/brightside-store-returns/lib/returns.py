"""Brightside's fictional orders and deterministic return policy."""

import re
from datetime import date

DEMO_DATE = date(2026, 11, 30)
RETURN_WINDOW_DAYS = 30
ORDERS = {
    "48001": date(2026, 10, 16),
    "48212": date(2026, 11, 24),
    "48213": date(2026, 11, 20),
}

ORDER_NUMBER = re.compile(r"\b[0-9]{5}\b")
POLICY_CLAIM = re.compile(r"\b(?:[0-9]+|thirty|sixty)[ -]+days?\b", re.I)


def latest_order(messages: list[str]) -> str:
    for message in reversed(messages):
        order_numbers = ORDER_NUMBER.findall(message)
        if order_numbers:
            return order_numbers[-1]
    return ""


def customer_gave_reason(reason: str, messages: list[str]) -> bool:
    reason = reason.strip()
    if not any(character.isalpha() for character in reason) or POLICY_CLAIM.search(reason):
        return False
    return any(
        reason.casefold() in message.casefold() and not POLICY_CLAIM.search(message)
        for message in messages
    )


def check_window(order_date: date, today: date = DEMO_DATE) -> str:
    days_since_order = (today - order_date).days
    if days_since_order < 0:
        return "invalid_order_date"
    if days_since_order > RETURN_WINDOW_DAYS:
        return "outside_window"
    return "inside_window"
