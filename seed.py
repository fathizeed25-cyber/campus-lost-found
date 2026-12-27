"""Load 10 made-up items so there is something to search. Run: python seed.py"""
from datetime import date, timedelta

import db

# description, area, days ago, question, answer, collection details
ITEMS = [
    ("Blue metal water bottle with a mountain sticker", "Sports Hall", 2, "What is written under the bottle?", "The letter K", "Sports Hall reception, weekdays 9 to 17"),
    ("Grey backpack with a broken front zip", "Library", 3, "What is in the small pocket?", "A green pen", "Library front desk, ask for Sam"),
    ("White wireless earbuds in a round case", "Cafeteria", 1, "What is scratched on the case?", "A star", "Cafeteria till number 2"),
    ("Silver key ring with three keys and a wooden fish", "Parking", 4, "What color is the smallest key?", "Gold", "Parking office, ground floor"),
    ("Black folding umbrella with a curved handle", "Lecture Halls", 2, "What color is the inside?", "Purple", "Lecture Hall B, caretaker's room"),
    ("Red wool scarf with white stripes", "Dormitories", 5, "What does the label say?", "Handmade", "Dormitory 1 reception"),
    ("Scientific calculator with a cracked cover", "Lecture Halls", 1, "What is drawn inside the cover?", "A smiley", "Mathematics office, room 114"),
    ("Brown leather notebook with an elastic band", "Library", 1, "What is on the first page?", "A shopping list", "Library front desk, ask for Sam"),
    ("Green rain jacket, size M", "Cafeteria", 3, "What is in the left pocket?", "A bus ticket", "Cafeteria till number 1"),
    ("Black phone with a clear case", "Library", 2, "What is behind the clear case?", "A pressed flower", "Library front desk, ask for Alex"),
]


def main():
    db.init()
    if db.one("SELECT id FROM items LIMIT 1"):
        print("The database already has items. Delete lostfound.db first to start again.")
        return
    for description, area, days_ago, question, answer, collection in ITEMS:
        found = (date.today() - timedelta(days=days_ago)).isoformat()
        token = db.add_item(description, "", area, found, question, answer, collection)
        print(f"{description}\n  finder link: http://127.0.0.1:5000/manage/{token}")
    print(f"Loaded {len(ITEMS)} items.")


if __name__ == "__main__":
    main()
