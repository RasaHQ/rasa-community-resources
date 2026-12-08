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
