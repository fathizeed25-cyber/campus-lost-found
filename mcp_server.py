"""MCP server exposing public lost-and-found item lookups."""

from datetime import date

from mcp.server import MCPServer

import db
import tools as item_tools
from app import AREAS


mcp = MCPServer("campus-lost-found")

SEARCH_PUBLIC_FIELDS = ("id", "description", "keywords", "area", "date_found")
ITEM_PUBLIC_FIELDS = ("id", "description", "area", "date_found")


def _validate_area_and_date(area: str, date_lost: str) -> None:
    if area not in AREAS:
        raise ValueError(f"area must be one of: {', '.join(AREAS)}")
    try:
        parsed_date = date.fromisoformat(date_lost)
    except (TypeError, ValueError) as error:
        raise ValueError("date_lost must be a valid YYYY-MM-DD date") from error
    if parsed_date.isoformat() != date_lost:
        raise ValueError("date_lost must be a valid YYYY-MM-DD date")
    if parsed_date > date.today():
        raise ValueError("date_lost cannot be in the future")


@mcp.tool()
def search_items(description: str, area: str, date_lost: str) -> list[dict]:
    """Find public candidate items for a description, area, and loss date."""
    _validate_area_and_date(area, date_lost)
    db.init()
    items = item_tools.search_items(description, area, date_lost)
    return [
        {field: item[field] for field in SEARCH_PUBLIC_FIELDS if field in item}
        for item in items
    ]


@mcp.tool()
def get_item(item_id: int) -> dict | None:
    """Get public details for an open item by its integer ID."""
    db.init()
    item = item_tools.get_item(item_id)
    if item is None:
        return None
    return {field: item[field] for field in ITEM_PUBLIC_FIELDS if field in item}


if __name__ == "__main__":
    mcp.run()
