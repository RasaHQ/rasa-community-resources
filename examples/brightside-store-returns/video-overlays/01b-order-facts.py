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
