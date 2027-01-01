"""Everything that touches the SQLite database."""
import json
import secrets
import sqlite3
from contextlib import closing

DB_PATH = "lostfound.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    keywords TEXT NOT NULL,       -- what the AI saw in the photo, or empty
    area TEXT NOT NULL,
    date_found TEXT NOT NULL,     -- YYYY-MM-DD, so comparing text compares dates
    question TEXT NOT NULL,
    answer TEXT NOT NULL,         -- private: only the finder's page shows it
    collection TEXT NOT NULL,     -- private: shown to an owner only after approval
    finder_token TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY,
    item_id INTEGER NOT NULL REFERENCES items(id),
    answer TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending, approved or rejected
    owner_token TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS item_vectors (
    item_id INTEGER NOT NULL REFERENCES items(id),
    model TEXT NOT NULL,
    vector TEXT NOT NULL,         -- the embedding of the public text, as JSON
    PRIMARY KEY (item_id, model)
);
"""

# Items that were already given back are hidden from search and new claims.
NOT_RETURNED = "id NOT IN (SELECT item_id FROM claims WHERE status = 'approved')"


def init():
    with closing(sqlite3.connect(DB_PATH)) as con:
        con.executescript(SCHEMA)


def query(sql, args=()):
    """Run one read query and return a list of dicts."""
    with closing(sqlite3.connect(DB_PATH)) as con:
        con.row_factory = sqlite3.Row
        return [dict(row) for row in con.execute(sql, args)]


def one(sql, args=()):
    rows = query(sql, args)
    return rows[0] if rows else None


def add_item(description, keywords, area, date_found, question, answer, collection):
    """Save an item and return the random code for the finder's private link."""
    token = secrets.token_urlsafe(16)
    with closing(sqlite3.connect(DB_PATH)) as con, con:
        con.execute(
            "INSERT INTO items (description, keywords, area, date_found, question,"
            " answer, collection, finder_token) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (description, keywords, area, date_found, question, answer, collection, token),
        )
    return token


def find_candidates(area, date_lost, limit=50):
    """Items from the same area, found on or after the day the owner lost theirs.

    limit=None returns all of them, for ranking by similarity.

    Only public columns are selected, so the secret answer and collection
    details cannot reach the AI or the results page.
    """
    return query(
        "SELECT id, description, keywords, area, date_found FROM items"
        f" WHERE area = ? AND date_found >= ? AND {NOT_RETURNED}"
        " ORDER BY date_found, id LIMIT ?",
        (area, date_lost, -1 if limit is None else limit),  # SQLite: -1 is no limit
    )


def get_vectors(model):
    """Saved embeddings as {item id: vector}."""
    rows = query("SELECT item_id, vector FROM item_vectors WHERE model = ?", (model,))
    return {row["item_id"]: json.loads(row["vector"]) for row in rows}


def save_vectors(model, vectors):
    with closing(sqlite3.connect(DB_PATH)) as con, con:
        con.executemany(
            "INSERT OR REPLACE INTO item_vectors (item_id, model, vector) VALUES (?, ?, ?)",
            [(item_id, model, json.dumps(vector)) for item_id, vector in vectors.items()],
        )


def get_open_item(item_id):
    """Public details plus the question, for the claim page."""
    return one(
        "SELECT id, description, area, date_found, question FROM items"
        f" WHERE id = ? AND {NOT_RETURNED}",
        (item_id,),
    )


def get_item_for_finder(token):
    return one("SELECT * FROM items WHERE finder_token = ?", (token,))


def add_claim(item_id, answer):
    """Save a claim and return the random code for the owner's private link."""
    token = secrets.token_urlsafe(16)
    with closing(sqlite3.connect(DB_PATH)) as con, con:
        con.execute(
            "INSERT INTO claims (item_id, answer, owner_token) VALUES (?, ?, ?)",
            (item_id, answer, token),
        )
    return token


def get_claims(item_id):
    return query("SELECT id, answer, status FROM claims WHERE item_id = ? ORDER BY id", (item_id,))


def get_claim_for_owner(token):
    """The claim, with collection details only if the finder approved it."""
    return one(
        "SELECT claims.status, items.description,"
        " CASE WHEN claims.status = 'approved' THEN items.collection END AS collection"
        " FROM claims JOIN items ON items.id = claims.item_id WHERE owner_token = ?",
        (token,),
    )


def decide(item_id, claim_id, status):
    """Approve or reject a pending claim. Approving one rejects the others."""
    with closing(sqlite3.connect(DB_PATH)) as con, con:
        changed = con.execute(
            "UPDATE claims SET status = ? WHERE id = ? AND item_id = ? AND status = 'pending'",
            (status, claim_id, item_id),
        ).rowcount
        if changed and status == "approved":
            con.execute(
                "UPDATE claims SET status = 'rejected' WHERE item_id = ? AND status = 'pending'",
                (item_id,),
            )
