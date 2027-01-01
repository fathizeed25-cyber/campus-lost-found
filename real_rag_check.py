"""Check retrieval and the photo step against the REAL Gemini models.

Run: python real_rag_check.py [photo.png]   (needs GEMINI_API_KEY)
Makes 1 photo call and 3 embedding calls. Uses a temporary database.
Without a photo argument it draws a simple black shape with a red square.
"""
import io
import logging
import mimetypes
import struct
import sys
import tempfile
import zlib
from datetime import date
from pathlib import Path

import ai
import app as web
import db
import tools

KINDS = ["water bottle", "backpack", "umbrella", "phone", "scarf", "calculator",
         "notebook", "jacket", "key ring", "pair of earbuds", "pair of glasses", "cap"]
COLORS = ["blue", "green", "grey", "white", "yellow"]
QUERY = "dark billfold, small red label"


def drawing():
    """A small PNG: a black rectangle with a red square on white."""
    def pixel(x, y):
        if 190 <= x < 230 and 120 <= y < 160:
            return b"\xd0\x20\x20"
        return b"\x18\x18\x18" if 60 <= x < 260 and 60 <= y < 200 else b"\xff\xff\xff"

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    rows = b"".join(b"\x00" + b"".join(pixel(x, y) for x in range(320)) for y in range(260))
    header = struct.pack(">IIBBBBB", 320, 260, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


class Problems(logging.Handler):
    def __init__(self):
        super().__init__()
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def post(client, description, photo=None):
    data = {"description": description, "area": "Library", "date_found": date.today().isoformat(),
            "question": "What is inside?", "answer": "a coin", "collection": "Front desk"}
    if photo:
        data["photo"] = photo
    assert client.post("/post", data=data, content_type="multipart/form-data").status_code == 302


def rank_of(item_id, results):
    ids = [item["id"] for item in results]
    return ids.index(item_id) + 1 if item_id in ids else None


def main():
    problems = Problems()
    logging.getLogger("tools").addHandler(problems)
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
        photo, name, kind = path.read_bytes(), path.name, mimetypes.guess_type(path.name)[0]
    else:
        photo, name, kind = drawing(), "drawing.png", "image/png"

    with tempfile.TemporaryDirectory() as folder:
        db.DB_PATH = str(Path(folder) / "check.db")
        db.init()
        client = web.app.test_client()
        for number in range(60):
            color, thing = COLORS[number % len(COLORS)], KINDS[number % len(KINDS)]
            db.add_item(f"{color} {thing}", "", "Library", date.today().isoformat(), "q", "a", "c")
        post(client, "Black wallet with a red sticker")
        known = db.one("SELECT MAX(id) AS id FROM items")["id"]

        results = tools.search_items(QUERY, "Library", date.today().isoformat())
        if problems.messages:
            print(f"NOT TESTED  retrieval: {problems.messages[0]}")
            return 1
        rank = rank_of(known, results)
        print(f"Embedding model: {ai.EMBED_MODEL}, 61 items, query '{QUERY}'")
        print(f"{'PASS' if rank else 'FAIL'}  known match rank: {rank or 'not in the top 10'}")

        # Photo step: the description says nothing, so only the photo can help.
        post(client, "Found item", (io.BytesIO(photo), name, kind))
        saved = db.one("SELECT id, keywords FROM items ORDER BY id DESC LIMIT 1")
        if not saved["keywords"]:
            print("NOT TESTED  photo step: Gemini returned no keywords")
            return 1
        print(f"Photo keywords from {ai.MODEL}: {saved['keywords']}")
        results = tools.search_items(saved["keywords"], "Library", date.today().isoformat())
        if problems.messages:
            print(f"NOT TESTED  photo retrieval: {problems.messages[0]}")
            return 1
        photo_rank = rank_of(saved["id"], results)
        print(f"{'PASS' if photo_rank else 'FAIL'}  photo item rank: {photo_rank or 'not in the top 10'}"
              " (searched with its own keywords)")
    return 0 if rank and photo_rank else 1


if __name__ == "__main__":
    sys.exit(main())
