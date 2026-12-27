"""Campus Lost & Found: the web pages."""
import secrets
from datetime import date

from flask import Flask, abort, flash, redirect, render_template, request, url_for

import ai
import db

AREAS = ["Library", "Cafeteria", "Sports Hall", "Lecture Halls", "Dormitories", "Parking"]

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)  # only signs the one-time notices
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # biggest upload: 10 MB


def read_text(source, name):
    """A required text field, or a 400 error page."""
    value = source.get(name, "").strip()
    if not value or len(value) > 500:
        abort(400, f"Please fill in '{name}' (500 characters at most).")
    return value


def read_area_and_date(source, date_name):
    area = source.get("area")
    if area not in AREAS:
        abort(400, "Please choose a campus area from the list.")
    try:
        day = date.fromisoformat(source.get(date_name, ""))
    except ValueError:
        abort(400, "Please enter a valid date.")
    if day > date.today():
        abort(400, "The date cannot be in the future.")
    return area, day.isoformat()


@app.context_processor
def shared_values():
    return {"areas": AREAS, "today": date.today().isoformat()}


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(413)
def show_error(error):
    text = "That photo is too big (10 MB at most)." if error.code == 413 else error.description
    return render_template("error.html", text=text), error.code


@app.get("/")
def home():
    return render_template("home.html")


# ---------- Finder ----------

@app.route("/post", methods=["GET", "POST"])
def post_item():
    if request.method == "GET":
        return render_template("post.html")

    form = request.form
    description = read_text(form, "description")
    area, date_found = read_area_and_date(form, "date_found")
    question = read_text(form, "question")
    answer = read_text(form, "answer")
    collection = read_text(form, "collection")

    keywords = ""
    photo = request.files.get("photo")
    if photo and photo.filename:
        if photo.mimetype not in ai.PHOTO_TYPES:
            abort(400, "The photo must be a JPEG, PNG, WebP or HEIC.")
        try:
            # The photo is only read here. The app never saves it.
            keywords = ai.photo_keywords(photo.read(), photo.mimetype)
        except ai.AIUnavailable as problem:
            flash(f"AI could not read the photo: {problem}. Searches will use your description only.")

    token = db.add_item(description, keywords, area, date_found, question, answer, collection)
    return redirect(url_for("manage", token=token))


@app.get("/manage/<token>")
def manage(token):
    item = db.get_item_for_finder(token) or abort(404)
    return render_template("manage.html", item=item, claims=db.get_claims(item["id"]))


@app.post("/manage/<token>/claims/<int:claim_id>")
def decide_claim(token, claim_id):
    item = db.get_item_for_finder(token) or abort(404)
    decision = request.form.get("decision")
    if decision not in ("approved", "rejected"):
        abort(400, "Please choose approve or reject.")
    db.decide(item["id"], claim_id, decision)
    return redirect(url_for("manage", token=token))


# ---------- Owner ----------

def find_matches(description, area, date_lost):
    """Filter with SQL, then rank by meaning. Returns (matches, usage, problem)."""
    items = db.find_candidates(area, date_lost)
    if not items:
        return [], None, None  # nothing to rank, so no AI call is needed
    usage = problem = None
    try:
        ranked, usage = ai.rank_with_gemini(description, items)
    except ai.AIUnavailable as error:
        problem = str(error)
        ranked = ai.rank_with_words(description, items)
    by_id = {item["id"]: item for item in items}
    matches = [{**by_id[item_id], "reason": reason} for item_id, reason in ranked]
    return matches, usage, problem


@app.get("/search")
def search():
    if "description" not in request.args:
        return render_template("search.html", matches=None)
    description = read_text(request.args, "description")
    area, date_lost = read_area_and_date(request.args, "date_lost")
    matches, usage, problem = find_matches(description, area, date_lost)
    return render_template("search.html", matches=matches, usage=usage, problem=problem)


@app.route("/items/<int:item_id>/claim", methods=["GET", "POST"])
def claim(item_id):
    item = db.get_open_item(item_id) or abort(404)
    if request.method == "GET":
        return render_template("claim.html", item=item)
    token = db.add_claim(item_id, read_text(request.form, "answer"))
    return redirect(url_for("claim_status", token=token))


@app.get("/claims/<token>")
def claim_status(token):
    return render_template("status.html", claim=db.get_claim_for_owner(token) or abort(404))


if __name__ == "__main__":
    db.init()
    app.run(host="127.0.0.1", port=5000)
