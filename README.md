# Campus Lost & Found

A small demo for the AI for Developers course. Finders post items, owners search
by meaning ("dark billfold" finds "black wallet"), and collection details stay
hidden until the finder approves the claim.

It uses Python, Flask, SQLite and the Google Gemini API.

> **Use made-up data only.** The demo uses Gemini's free tier, where Google may use
> what you send to improve its products. Do not enter real names, or photos of
> real IDs or cards.

## Set it up (Windows, PowerShell)

1. Install [Python 3.13](https://www.python.org/downloads/).
2. Open PowerShell in this folder and run:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   On Mac or Linux, use `python3 -m venv .venv`, and `.venv/bin/python` wherever
   you see `.\.venv\Scripts\python.exe`.

3. Create a free API key in [Google AI Studio](https://aistudio.google.com/apikey).
   Then set it for this PowerShell window. It asks for the key, so the key does not
   end up in your command history:

   ```powershell
   $env:GEMINI_API_KEY = Read-Host 'Gemini key'
   ```

   On Mac or Linux: `read -rs GEMINI_API_KEY && export GEMINI_API_KEY`

   Never put the key in a file in this folder. Without a key the site still works,
   but it uses simple word matching and says so on the page.

## Run it

```powershell
.\.venv\Scripts\python.exe seed.py    # optional: load 10 made-up items
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000. Press Ctrl+C to stop. To start again with an empty
list, stop the app and delete `lostfound.db`.

## How it works

1. **The finder posts an item.** A photo is optional (JPEG, PNG, WebP or HEIC, 10 MB at
   most). Gemini turns it into keywords, and the app does not save the photo. The finder
   gets a private link to a page that lists the claims.
2. **The owner searches.** The database first filters by area and date. Gemini then ranks
   what is left, and the page shows up to 3 matches, or none.
3. **The owner claims an item** by answering the secret question, and gets a private link
   to a page that shows the claim's status.
4. **The finder approves or rejects** the claim. Only after approval does the owner's page
   show the collection details.

The secret answer and collection details are never sent to Gemini.

## Two-minute demo

1. **I found something**: post "Black wallet with a red sticker", area Library, found
   today, with a secret question, answer and collection details. Keep the finder page open.
2. In a second tab, **I lost something**: search "dark billfold, small red label",
   area Library, lost today.
3. Click **This is mine** and answer the question. The page says it is waiting.
4. Reload the finder page and click **Approve**.
5. Reload the owner page. The collection details appear.

## Test it

```powershell
.\.venv\Scripts\python.exe -m pytest        # offline, with a fake model, no key needed
.\.venv\Scripts\python.exe real_check.py    # 4 searches on the real model, needs the key
```

`real_check.py` prints the result and the tokens used for each search. If Gemini did
not answer, it prints NOT TESTED, not PASS.

## The files

| File | What it does |
|---|---|
| `app.py` | The web pages: post, manage, search, claim, status |
| `ai.py` | The two Gemini requests, checks on the replies, and word matching. The model name is `MODEL` at the top |
| `db.py` | The two database tables and every query |
| `templates/`, `static/` | The HTML pages and their style |
| `seed.py` | Loads the made-up items |
| `tests/test_app.py` | The offline tests |
| `real_check.py` | The real-model check |

## Known limits

- There are no accounts. Anyone with a private link can use it, so keep it private.
- The area must be the same, and the item must be found on or after the day it was lost.
- Word matching is weak: "black phone with a red sticker" finds a black wallet with a
  red sticker, because three words are the same.
- If the free-tier rate limit is reached, searches use word matching until it resets.
