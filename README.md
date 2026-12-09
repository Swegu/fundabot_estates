# Funda Koop Bot

# **If anybody ever reads this, keep in mind this project is pure AI Slop with 0 development knowledge. It is made and meant for own use**

A Funda-only property monitoring bot for Telegram. It searches **Funda koop (buy) listings** and sends a Telegram notification when a new matching listing appears.

The bot runs as one Docker container with SQLite. Search settings are stored in SQLite and controlled from Telegram. The interface supports English and Dutch, guided emoji-button configuration, per-chat filters, per-chat seen state, test mode, and Funda failure backoff.

The search client fetches Funda's public koop search pages using `curl_cffi` and parses listing metadata with `BeautifulSoup`; supported filters include location, price, living area, rooms, bedrooms, property type, energy label, construction year, publication date, and radius. Already-seen listing URLs are skipped before fetching detail pages to minimize requests.

## Quick Start (One Command)

**Stable (`main`)** and **Beta v2.0 (`beta`)** are published as **two separate Docker packages** with separate container names, directories, and databases — so you can run **both at the same time** on the same machine (just use a separate Telegram bot token from `@BotFather` for each):

- **Install Stable (`main`)** (`ghcr.io/swegu/fundabot_estates:latest`, container `funda-koop-bot`, dir `./fundabot_estates`):
  ```bash
  curl -fsSL https://raw.githubusercontent.com/Swegu/fundabot_estates/main/setup.sh | bash
  ```
- **Install Beta v2.0 (`beta`)** (`ghcr.io/swegu/fundabot_estates_beta:latest`, container `funda-koop-bot-beta`, dir `./fundabot_estates_beta`):
  ```bash
  curl -fsSL https://raw.githubusercontent.com/Swegu/fundabot_estates/beta/setup.sh | bash
  ```

## Configure `.env`

```env
TELEGRAM_BOT_TOKEN=your_bot_token
ALLOWED_CHAT_IDS=
DB_PATH=/data/funda-koop.sqlite3
POLL_INTERVAL_SECONDS=600
MAX_SEARCH_PAGES=2
NOTIFY_ON_FIRST_RUN=false
TEST_MODE=false
FUNDA_BACKOFF_BASE_SECONDS=60
FUNDA_BACKOFF_MAX_SECONDS=1800
```

`ALLOWED_CHAT_IDS` (optional) takes a comma-separated list of Telegram chat IDs allowed to use the bot and be polled. Leave empty to allow all chats.

`POLL_INTERVAL_SECONDS=600` checks each active search about every 10 minutes.

`MAX_SEARCH_PAGES=2` limits each search to two Funda result pages per normal polling cycle.

Funda failures use exponential backoff starting at 60 seconds and capped at 30 minutes. Backoff is tracked independently per Telegram search.

`TEST_MODE=true` disables live Funda polling and makes `/test` run against synthetic listings from `app/test_data.py` for offline end-to-end filter/notification testing.

## Start

```bash
docker compose up -d --build
docker compose logs -f
```

The Docker image (`ghcr.io/swegu/fundabot_estates:latest`) starts one production entry point:

```text
python -u -m app.runner_main
```

## Telegram UX

Send `/start`.

After that, the bot shows a guided button interface with:
- Interactive inline pickers for **radius**, **property type** (multi-select), **energy label** (multi-select), and **posted within**
- Cancel buttons on prompts and confirmation before clearing all filters
- Quick-action buttons for **Check now** (`/check`), **Status** (`/status`), and **Funda link** (`/link`)
- Flexible range input supporting shorthand like `/price 300k 500k` or `/price 300.000 500.000`
- Rich listing alerts showing price, price per m², living area, rooms/bedrooms, energy label, construction year, and a direct **View on Funda** button
- Automatic Telegram `/` command menu registration on startup

The commands remain available for power users:

```text
/filters
/check
/status
/language
/price 300k 500k
/sqm 80 150
/rooms 3 6
/bedrooms 2 4
/year 1990 2026
/city Rotterdam+Utrecht
/type house+apartment
/energy A+B+C
/radius 10
/posted 3
/on
/off
/clear
/link
/test
/diagnose
```

## Test mode

Set:

```env
TEST_MODE=true
```

Then use `/test`. Live Funda requests are disabled in this mode. The synthetic test data exercises filter matching, notification delivery, and duplicate/seen-listing handling. Use `/diagnose` to inspect raw HTTP responses from Funda when troubleshooting connectivity or bot blocks.

Return to production with:

```env
TEST_MODE=false
```

## Monitoring behavior

For every active Telegram search, the monitor builds a Funda **koop** search, requests the configured number of pages, skips detail fetches for already-seen URLs, tracks seen listings per chat in SQLite (WAL mode), and sends notifications for new matches.

Failures do not stop the bot. Each search gets its own exponential retry schedule. A successful search resets its failure state and sends a recovery message when it previously failed. Use `/status` at any time to inspect live health, last success, next scheduled run, and any recent errors.

## Project structure

```text
fundabot_estates/
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── requirements.txt
├── .env.example
├── app/
│   ├── __init__.py
│   ├── bot.py              # Single production Telegram UI
│   ├── config.py           # Environment configuration
│   ├── db.py               # SQLite storage and migrations
│   ├── funda.py            # Funda website scraping integration
│   ├── notifier.py         # New-listing notifications
│   ├── status_notifier.py  # Startup/error/recovery messages
│   ├── runtime_status.py   # In-memory search health state
│   ├── runner_main.py      # Single production monitor + Telegram entry point
│   ├── test_bot.py         # /test and /diagnose handlers
│   └── test_data.py        # Synthetic listings for test mode
└── tests/                  # Offline pytest unit test suite
```

## Notes

- The project is intentionally limited to **Funda** and **koop** listings.
- Funda's public HTML structure and bot protections can change over time.
