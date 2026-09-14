# Funda Koop Bot

A Funda-only property monitoring bot for Telegram. It searches **Funda koop (buy) listings** and sends a Telegram notification when a new matching listing appears.

The project runs as one Docker container with SQLite. Search settings are stored in SQLite and can be changed from Telegram, so you do **not** need to rebuild the container every time you change your filters.

> **Current status:** the Telegram filter interface is implemented, but the underlying Funda request is still based on a captured Funda `_msearch` request. The bot currently applies the Telegram filters to the listings returned by that request. Dynamic generation of the Funda `_msearch` request will be added later.

## 1. What you need

- Docker and Docker Compose
- A Telegram account
- A Telegram bot token from BotFather
- A captured Funda `_msearch` request

## 2. Get a Telegram bot

1. Open Telegram and message **@BotFather**.
2. Send `/newbot`.
3. Choose a name and username for the bot.
4. BotFather will give you a token. Keep it private.
5. Start a conversation with your new bot and send it `/start`.

You only need the bot token for the current version. The chat ID is detected from the Telegram conversation and stored in the bot's search configuration.

## 3. Capture the Funda search request

The current Funda scraper uses Funda's internal search endpoint rather than scraping the HTML page.

1. Open Funda and select **Koop**.
2. Configure a broad search that covers the properties you want the bot to monitor.
3. Open your browser's **Developer Tools → Network**.
4. Reload the Funda search results.
5. Search the network requests for `_msearch`.
6. Find the request to something similar to:

   `https://listing-search-wonen-production.funda.io/_msearch`

7. Record:
   - the request URL → `FUNDA_QUERY_URL`
   - the HTTP method → `FUNDA_METHOD`
   - required request headers → `FUNDA_HEADERS`
   - the request body → `FUNDA_POST_DATA`

The exact request format can change when Funda changes its website. The captured request should therefore be treated as configuration, not hard-coded application logic.

## 4. Configure `.env`

Copy the example file:

```bash
cp .env.example .env
```

Then edit `.env`:

```env
TELEGRAM_BOT_TOKEN=your_bot_token

FUNDA_QUERY_URL=https://listing-search-wonen-production.funda.io/_msearch
FUNDA_METHOD=POST
FUNDA_HEADERS={"Content-Type":"application/x-ndjson"}
FUNDA_POST_DATA={...captured request body...}

DB_PATH=/data/funda-koop.sqlite3
POLL_INTERVAL_SECONDS=300
NOTIFY_ON_FIRST_RUN=false
```

`POLL_INTERVAL_SECONDS=300` means the bot checks Funda every 5 minutes.

`NOTIFY_ON_FIRST_RUN=false` is recommended. On the first run, existing matching listings are added to the database without sending a notification for every existing property.

## 5. Start the bot

From the repository directory:

```bash
docker compose up -d --build
```

Check the logs:

```bash
docker compose logs -f
```

Stop it with:

```bash
docker compose down
```

The SQLite database is stored in `./data/funda-koop.sqlite3`, so the seen-listing history survives container restarts and rebuilds.

## 6. Use the Telegram bot

Open your bot in Telegram and send:

```text
/start
```

You will get the filter menu.

### Available commands

| Command | Example | Purpose |
|---|---|---|
| `/start` | `/start` | Open the bot and filter menu |
| `/help` | `/help` | Show available commands |
| `/filters` | `/filters` | Show your current search filters |
| `/status` | `/status` | Show your current search filters |
| `/price` | `/price 300000 500000` | Set minimum and maximum price |
| `/sqm` | `/sqm 80` | Set minimum living area |
| `/city` | `/city Rotterdam` | Search one city |
| `/city` | `/city` | Clear the city filter |
| `/on` | `/on` | Enable monitoring |
| `/off` | `/off` | Disable monitoring |
| `/link` | `/link` | Show a Funda search URL based on your filters |

Use `0` for no price limit:

```text
/price 0 500000
```

or:

```text
/price 300000 0
```

For example:

```text
/city Rotterdam
/price 300000 500000
/sqm 80
/on
```

Then use `/filters` to verify the settings.

## 7. How notifications work

Every polling cycle the bot:

1. Requests listings from the configured Funda search.
2. Applies the Telegram search filters.
3. Checks whether each listing URL has already been seen.
4. Stores new listings in SQLite.
5. Sends a Telegram notification for new matching listings.

A listing is identified by its Funda URL, so the same property is not repeatedly notified on every polling cycle.

## 8. Changing filters

You can change filters while the Docker container is running. For example:

```text
/price 350000 600000
/sqm 100
/city Den Haag
```

There is no need to restart Docker after changing filters.

## 9. Troubleshooting

### Bot does not respond

Check the container logs:

```bash
docker compose logs -f
```

Make sure `TELEGRAM_BOT_TOKEN` is correct.

### No listings are found

First check that the captured `FUNDA_POST_DATA` is still valid. Funda's internal API is undocumented and can change.

You can also test the parser locally:

```bash
pip install -r requirements.txt
python -c "from app.config import Config; from app import funda; listings = funda.parse(funda.fetch(Config())); print(len(listings)); print(listings[0] if listings else 'no results')"
```

### Existing listings generate many notifications

Keep:

```env
NOTIFY_ON_FIRST_RUN=false
```

The first run will seed the database silently. New listings found during later polling cycles will generate notifications.

### Reset all seen listings

Stop the container and remove the SQLite database:

```bash
docker compose down
rm -f ./data/funda-koop.sqlite3
docker compose up -d --build
```

This makes the next startup a first run again.

## 10. Important current limitation

The Telegram filters currently work as **post-filters** on the listings returned by the captured Funda request.

For example, if the captured Funda request only searches Rotterdam, changing the Telegram city to Amsterdam cannot make the scraper retrieve Amsterdam listings that were never returned by Funda.

The next development step is to make the bot construct the Funda search request dynamically from the Telegram filters. That will allow the Telegram settings to control the actual Funda search rather than only filtering its results.

## Project structure

```text
hestia_estates/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── app/
    ├── bot.py       # Telegram commands and filter UI
    ├── config.py    # Environment configuration
    ├── db.py        # SQLite storage
    ├── funda.py     # Funda request and parser
    ├── main.py      # Monitoring loop + Telegram application
    └── notifier.py  # Telegram notifications
```

## Notes

- This project is intentionally limited to **Funda** and **koop** listings.
- Funda's internal `_msearch` endpoint is undocumented and may change without notice.
- Do not commit `.env` to Git; it contains your Telegram bot token and potentially private Funda request data.
