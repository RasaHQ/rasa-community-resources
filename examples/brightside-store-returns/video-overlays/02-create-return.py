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
