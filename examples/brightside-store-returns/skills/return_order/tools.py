"""Native Mantle tools for checking and recording a fictional return."""

from datetime import date

from rasa.mantle.tools.decorator import ToolContext, tool
from rasa.mantle.tools.result import ToolResult
from rasa.shared.core.events import UserUttered

from lib.returns import ORDERS, RETURN_WINDOW_DAYS, check_window, customer_gave_reason, latest_order


def _customer_texts(context: ToolContext) -> list[str]:
    return [event.text or "" for event in context.events if isinstance(event, UserUttered)]


def _remember_lookup(
    context: ToolContext, order_number: str, order_date: date, status: str
) -> dict:
    date_text = order_date.isoformat()
    inside_window = status == "inside_window"
    context.memory.set("order_date", date_text)
    context.memory.set("within_return_window", inside_window)
    return {
        "status": status,
        "order_number": order_number,
        "order_date": date_text,
        "within_return_window": inside_window,
        "return_window_days": RETURN_WINDOW_DAYS,
    }


@tool(description="Look up the current order and check its 30-day return window.")
async def action_get_order(
    order_number: str, context: ToolContext, reason: str = ""
) -> ToolResult:
    """Check the latest order number and the reason supplied by the customer."""
    context.memory.set("checked_order", "")
    context.memory.set("checked_reason", "")
    context.memory.set("order_date", "")
    context.memory.set("within_return_window", False)
    texts = _customer_texts(context)
    if not order_number or order_number != latest_order(texts):
        return ToolResult(llm_response={"status": "order_number_required"})
    order_date = ORDERS.get(order_number)
    if order_date is None:
        return ToolResult(llm_response={"status": "unknown_order"})

    result = _remember_lookup(context, order_number, order_date, check_window(order_date))
    if result["within_return_window"]:
        if not customer_gave_reason(reason, texts):
            result["status"] = "reason_required"
        else:
            context.memory.set("checked_order", order_number)
            context.memory.set("checked_reason", reason.strip())
    return ToolResult(llm_response=result)


@tool(description="Record a fictional return after the customer confirms.")
async def action_create_return(order_number: str, context: ToolContext) -> ToolResult:
    """Record the customer-confirmed return.

    Args:
        order_number: The eligible order read back to the customer for confirmation.
    """
    if (
        order_number != context.memory.get("checked_order")
        or order_number != latest_order(_customer_texts(context))
        or order_number not in ORDERS
        or check_window(ORDERS[order_number]) != "inside_window"
    ):
        return ToolResult(llm_response={"status": "fresh_check_required"})

    orders = context.memory.get("booked_orders") or []
    status = "already_booked" if order_number in orders else "booked"
    if status == "booked":
        context.memory.set("booked_orders", [*orders, order_number])
    return ToolResult(llm_response={"status": status, "reference": f"BR-{order_number}"})
