"""Record a simulated review within the current Mantle session."""

from rasa.mantle.tools.decorator import ToolContext, tool
from rasa.mantle.tools.result import ToolResult


@tool(description="Record a simulated staff review request with no external transfer.")
async def record_staff_review(context: ToolContext) -> ToolResult:
    context.memory.set("review_status", "requested")
    return ToolResult(llm_response={"status": "simulated_staff_review_recorded"})
