"""Native Mantle tools for checking and recording a fictional return."""

from rasa.mantle.tools.decorator import ToolContext, tool
from rasa.mantle.tools.result import ToolResult
from rasa.shared.core.events import UserUttered

from lib.returns import ORDERS, RETURN_WINDOW_DAYS, check_window, customer_gave_reason, latest_order


def _customer_texts(context: ToolContext) -> list[str]:
    return [event.text or "" for event in context.events if isinstance(event, UserUttered)]


@tool(description="Check the customer's current order and stated reason against the Brightside return policy.")
async def check_return(order_number: str, context: ToolContext, reason: str = "") -> ToolResult:
    """Check a return.

    Args:
        order_number: The customer's latest five-digit order number.
        reason: The customer's reason in their own words, if given.
    """
    context.memory.set("checked_order", "")
    context.memory.set("checked_reason", "")
    texts = _customer_texts(context)
    if not order_number or order_number != latest_order(texts):
        return ToolResult(llm_response={"status": "order_number_required"})
    order_date = ORDERS.get(order_number)
    if order_date is None:
        return ToolResult(llm_response={"status": "unknown_order"})

    status = check_window(order_date)
    if status == "inside_window":
        if not customer_gave_reason(reason, texts):
            return ToolResult(llm_response={"status": "reason_required"})
        context.memory.set("checked_reason", reason.strip())
        context.memory.set("checked_order", order_number)
    return ToolResult(llm_response={
        "status": status,
        "order_number": order_number,
        "order_date": order_date.isoformat(),
        "return_window_days": RETURN_WINDOW_DAYS,
    })


@tool(description="Record a fictional return after the engine confirms it with the customer.")
async def book_return(order_number: str, context: ToolContext) -> ToolResult:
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
