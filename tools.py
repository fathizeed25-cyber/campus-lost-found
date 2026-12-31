"""Public item lookup helpers."""

import db


def search_items(description: str, area: str, date_lost: str) -> list[dict]:
    """Return public candidate item fields for an area and loss date."""
    return db.find_candidates(area, date_lost)


def get_item(item_id: int) -> dict | None:
    """Return public item details without the secret question."""
    item = db.get_open_item(item_id)
    if item is None:
        return None
    public_fields = ("id", "description", "area", "date_found")
    return {field: item[field] for field in public_fields if field in item}
