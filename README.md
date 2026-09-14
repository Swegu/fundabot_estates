# funda-koop-bot

A minimal, single-user version of [Hestia](https://github.com/wtfloris/hestia), scoped down to
just Funda, just buy (koop) listings, and a Telegram notification when a new match appears.
No Postgres, no web UI, no multi-user subscriptions — one SQLite file and one container.

## How it works

Every `POLL_INTERVAL_SECONDS`, the container replays a Funda search request (the one you
capture below, with your filters already baked in), parses the results, applies optional extra
filters, and sends a Telegram message for any listing URL it hasn't seen before. The first run
seeds the database silently so you don't get flooded with every current listing on day one.


## How to setup:



## 1. Capture the Funda request

Funda's search results are loaded via an internal search API, not plain HTML — same as the
rental listings the original Hestia parses. To get the exact request for **your** search:

1. Go to funda.nl, switch to **Koop**, and set up your search exactly how you want it (price
   range, location/radius, property type, etc.) — Funda's own filters are more reliable than
   re-implementing them here.
2. Open your browser's DevTools → Network tab, filter for `_msearch`, and reload the results
   page (or scroll/page through once).
3. Find the request to something like `https://listing-search-wonen-production.funda.io/_msearch`.
4. Copy:
   - the full URL → `FUNDA_QUERY_URL`
   - the request method (almost certainly POST) → `FUNDA_METHOD`
   - any headers Funda requires beyond a normal browser UA (check for something like
     `Content-Type: application/x-ndjson`) → `FUNDA_HEADERS`, as a JSON object
   - the request body → `FUNDA_POST_DATA`, as a JSON object

This is the same manual step the original project's README asks contributors to do for any new
site — Funda's API isn't public/documented, and the exact query shape depends on your filters,
so it has to come from a real captured request rather than being guessed.

5. Run it once locally to sanity-check the response shape before deploying:

   ```bash
   pip install -r requirements.txt
   python -c "
   from app.config import Config
   from app import funda
   listings = funda.parse(funda.fetch(Config()))
   print(len(listings), 'listings')
   print(listings[0] if listings else 'no results')
   "
   ```

   If you see a warning like `No 'selling_price' in price object, got: {...}`, Funda's field name
   for the buy price differs from what's assumed in `app/funda.py`. The warning prints the real
   `price` object — open `app/funda.py` and swap `selling_price` for whatever key you see there.
   That's the one line most likely to need a tweak.

## 2. Set up Telegram

1. Message [@BotFather](https://t.me/BotFather) → `/newbot` → copy the token → `TELEGRAM_BOT_TOKEN`.
2. Message your new bot anything (so it can message you back), then visit
   `https://api.telegram.org/bot<token>/getUpdates` and copy your `chat.id` → `TELEGRAM_CHAT_ID`.

## 3. Configure and run

```bash
cp .env.example .env
# fill in .env with the values from steps 1 and 2

docker compose up -d --build
docker compose logs -f
```

Listings are stored in `./data/funda-koop.sqlite3` (mounted volume, survives restarts/rebuilds).

## Notes

- Funda may change field names, endpoints, or add bot protection at any time — this is scraping
  an undocumented internal API, same as the original project does for every site it supports.
  If it silently stops finding results, redo step 1.
- `MIN_PRICE` / `MAX_PRICE` / `MIN_SQM` / `CITIES` are optional belt-and-braces filters applied
  after parsing, in case you ever want to loosen the Funda-side query without loosening what
  actually reaches your phone.
