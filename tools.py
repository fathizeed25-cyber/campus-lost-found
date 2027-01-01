"""Public item lookup helpers."""

import logging
import math

import ai
import db

TOP_K = 10
log = logging.getLogger(__name__)  # writes to stderr, so it is safe under MCP stdio


def _similarity(a, b):
    """Cosine similarity: 1 means the same direction."""
    length = math.hypot(*a) * math.hypot(*b)
    return sum(x * y for x, y in zip(a, b)) / length if length else 0.0


def _order_by_embedding(description, items):
    """Most similar first. Item vectors are saved, so each is computed once."""
    vectors = db.get_vectors(ai.EMBED_MODEL)
    new = [item for item in items if item["id"] not in vectors]
    for start in range(0, len(new), ai.EMBED_BATCH):
        batch = new[start:start + ai.EMBED_BATCH]
        made = ai.embed([ai.item_text(item) for item in batch])
        fresh = {item["id"]: vector for item, vector in zip(batch, made)}
        db.save_vectors(ai.EMBED_MODEL, fresh)  # kept even if a later batch fails
        vectors.update(fresh)
    query = ai.embed([ai.query_text(description)])[0]
    return sorted(items, key=lambda item: -_similarity(query, vectors[item["id"]]))


def search_items(description: str, area: str, date_lost: str) -> list[dict]:
    """Return up to 10 public items from the area and dates, most similar first.

    Without a working embedding model, items are ordered by shared words instead.
    """
    items = db.find_candidates(area, date_lost, limit=None)
    if not items:
        return []
    try:
        ranked = _order_by_embedding(description, items)
    except ai.AIUnavailable as problem:
        log.warning("Embeddings unavailable (%s). Ordering by shared words.", problem)
        ranked = ai.order_by_words(description, items)
    return ranked[:TOP_K]


def get_item(item_id: int) -> dict | None:
    """Return public item details without the secret question."""
    item = db.get_open_item(item_id)
    if item is None:
        return None
    public_fields = ("id", "description", "area", "date_found")
    return {field: item[field] for field in public_fields if field in item}
