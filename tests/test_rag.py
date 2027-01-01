"""Offline tests for retrieval. The embedding model is FAKE: these check the
plumbing (ranking, limits, filters, caching, privacy), not Gemini's quality.
For a real rank run real_rag_check.py with a key."""
import io
import json
import sys
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import ai
import app as web
import db
import tools

TODAY = date.today().isoformat()
PUBLIC = {"id", "description", "keywords", "area", "date_found"}
# Words in the same group mean the same thing to the fake model.
CONCEPTS = [
    {"wallet", "billfold"}, {"black", "dark"}, {"red", "crimson"}, {"sticker", "label", "decal"},
    {"bottle"}, {"backpack", "rucksack"}, {"umbrella"}, {"phone"}, {"scarf"}, {"blue"},
]


def fake_vector(text):
    found = ai.words(text.split(": ", 2)[-1])
    return [float(len(found & group)) for group in CONCEPTS] + [0.1]


@pytest.fixture(autouse=True)
def database(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "rag.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    db.init()


@pytest.fixture
def embedded(monkeypatch):
    """Use the fake model and record every batch of texts sent to it."""
    batches = []

    def embed(texts):
        batches.append(list(texts))
        return [fake_vector(text) for text in texts]

    monkeypatch.setattr(ai, "embed", embed)
    return batches


def add(description, area="Library", date_found=TODAY, keywords=""):
    db.add_item(description, keywords, area, date_found, "secret question", "secret answer", "secret desk")
    return db.one("SELECT MAX(id) AS id FROM items")["id"]


def add_distractors(count=60):
    kinds = ["bottle", "backpack", "umbrella", "phone", "scarf"]
    for number in range(count):
        add(f"Blue {kinds[number % len(kinds)]} number {number}")


def test_known_match_among_more_than_50_is_in_the_top_10(embedded):
    add_distractors()
    wallet = add("Black wallet with a red sticker")  # added last: past the old 50-row limit
    results = tools.search_items("dark billfold, small red label", "Library", TODAY)
    ids = [item["id"] for item in results]
    print(f"FAKE model: known match at rank {ids.index(wallet) + 1} of 61 items")
    assert len(results) == 10
    assert ids[0] == wallet


def test_results_are_ordered_by_similarity(embedded):
    low = add("Red umbrella")
    high = add("Black wallet with a red sticker")
    middle = add("Black wallet")
    results = tools.search_items("black wallet red sticker", "Library", TODAY)
    assert [item["id"] for item in results] == [high, middle, low]


def test_only_public_fields_are_returned_and_embedded(embedded):
    add("Black wallet")
    results = tools.search_items("wallet", "Library", TODAY)
    assert set(results[0]) == PUBLIC
    assert "secret" not in str(results) + str(embedded)
    assert set(tools.get_item(results[0]["id"])) == PUBLIC - {"keywords"}


def test_area_date_and_returned_items_are_filtered_out(embedded):
    kept = add("Black wallet")
    add("Black wallet", area="Parking")
    add("Black wallet", date_found=(date.today() - timedelta(days=5)).isoformat())
    returned = add("Black wallet")
    db.add_claim(returned, "mine")
    db.decide(returned, 1, "approved")
    assert [item["id"] for item in tools.search_items("wallet", "Library", TODAY)] == [kept]


def test_no_candidates_means_no_model_call(embedded):
    assert tools.search_items("wallet", "Library", TODAY) == []
    assert embedded == []


def test_item_vectors_are_computed_once_and_in_batches(embedded, monkeypatch):
    monkeypatch.setattr(ai, "EMBED_BATCH", 25)
    add_distractors()
    tools.search_items("bottle", "Library", TODAY)
    assert [len(batch) for batch in embedded] == [25, 25, 10, 1]
    embedded.clear()
    tools.search_items("phone", "Library", TODAY)
    assert [len(batch) for batch in embedded] == [1]  # only the new query


def test_without_a_key_items_are_ordered_by_shared_words(caplog):
    add_distractors()
    wallet = add("Black wallet with a red sticker")
    results = tools.search_items("black wallet", "Library", TODAY)
    assert len(results) == 10 and results[0]["id"] == wallet
    assert "no API key is set" in caplog.text


def test_real_sdk_returns_one_vector_per_text_and_reports_rate_limits(monkeypatch):
    """The real Google SDK against a local server standing in for Gemini."""
    received, status = [], [200]

    class Embeddings(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append((self.path, body))
            reply = json.dumps({"embeddings": [{"values": [1.0, 2.0]} for _ in body["requests"]]})
            self.send_response(status[0])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply.encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Embeddings)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-tests")
    monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    try:
        assert ai.embed(["one", "two", "three"]) == [[1.0, 2.0]] * 3
        status[0] = 429
        with pytest.raises(ai.AIUnavailable, match="rate limit"):
            ai.embed(["one"])
    finally:
        server.shutdown()
        server.server_close()
    path, body = received[0]
    assert path.endswith(f"{ai.EMBED_MODEL}:batchEmbedContents")
    assert len(body["requests"]) == 3


def test_photo_upload_to_retrieval_with_mocked_gemini(embedded, monkeypatch):
    """MOCKED photo step: the upload form and database are real, Gemini is not."""
    seen = {"type": "wallet", "color": "black", "material": "", "marks": "red sticker"}
    monkeypatch.setattr(ai, "ask_gemini", lambda *args: (seen, {}))
    add_distractors()
    response = web.app.test_client().post("/post", content_type="multipart/form-data", data={
        "description": "Found item", "area": "Library", "date_found": TODAY,
        "question": "q", "answer": "a", "collection": "c",
        "photo": (io.BytesIO(b"PHOTO-BYTES"), "w.png", "image/png"),
    })
    assert response.status_code == 302
    best = tools.search_items("dark billfold, red label", "Library", TODAY)[0]
    assert best["description"] == "Found item"
    assert best["keywords"] == "wallet, black, red sticker"
