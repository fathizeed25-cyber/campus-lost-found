"""Check the four agreed searches against the REAL Gemini model.

Run: python real_check.py   (needs GEMINI_API_KEY; makes 4 API calls)
Uses a temporary database, so your demo data is not touched.
"""
import sys
import tempfile
from datetime import date
from pathlib import Path

import ai
import app as web
import db

SEARCHES = [  # (what the owner types, should it match?)
    ("dark billfold, small red label", True),
    ("crimson decal on a leather card holder", True),
    ("black phone with a red sticker", False),
    ("blue water bottle", False),
]


def main():
    today = date.today().isoformat()
    failed = 0
    with tempfile.TemporaryDirectory() as folder:
        db.DB_PATH = str(Path(folder) / "check.db")
        db.init()
        response = web.app.test_client().post("/post", data={
            "description": "Black wallet with a red sticker", "area": "Library", "date_found": today,
            "question": "What is inside?", "answer": "a coin", "collection": "Front desk",
        })
        assert response.status_code == 302, "posting the wallet failed"

        print(f"Model: {ai.MODEL}")
        for text, should_match in SEARCHES:
            matches, usage, problem = web.find_matches(text, "Library", today)
            if problem:  # word matching answered, so this says nothing about the model
                result, detail = "NOT TESTED", problem
            else:
                result = "PASS" if bool(matches) == should_match else "FAIL"
                detail = f"tokens: {usage['input']} in, {usage['output']} out"
            failed += result != "PASS"
            print(f"{result}  '{text}'  expected {'match' if should_match else 'no match'},"
                  f" got {'match' if matches else 'no match'}  ({detail})")
            for match in matches:
                print(f"      reason: {match['reason']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
