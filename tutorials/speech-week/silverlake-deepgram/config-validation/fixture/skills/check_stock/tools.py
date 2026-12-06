"""Synthetic, read-only stock data. No shop account or external API is connected."""
from rasa.mantle.tools.decorator import ToolContext, tool
from rasa.mantle.tools.result import ToolResult

STOCK = {"monstera": 7, "fern": 0, "cactus": 12}


@tool(description="Look up stock for a plant name. All quantities are fictional demo data.")
async def check_stock(plant: str, context: ToolContext = None) -> ToolResult:
    name = plant.strip().lower()
    if name not in STOCK:
        return ToolResult(llm_response={"found": False, "plant": name, "available_plants": list(STOCK)})
    return ToolResult(llm_response={"found": True, "plant": name, "quantity": STOCK[name]})
