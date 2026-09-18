# Funda Koop Bot

# **If anybody ever reads this, keep in mind this project is pure AI Slop with 0 development knowledge. It is made and meant for own use**




A Funda-only property monitoring bot for Telegram. It searches **Funda koop (buy) listings** and sends a Telegram notification when a new matching listing appears.

The bot runs as one Docker container with SQLite. Search settings are stored in SQLite and controlled from Telegram. The interface supports Dutch and English, guided emoji-button configuration, per-chat filters, per-chat seen state, test mode and Funda failure backoff.

The search client uses Funda's app-facing JSON API through `pyfunda`; supported filters include location, price, living area, rooms, bedrooms, property type, energy label, construction year and radius. Funda does not provide a public developer API, so this integration relies on undocumented app-facing endpoints.

## Configure `.env`

```env
TELEGRAM_BOT_TOKEN=your_bot_token
DB_PATH=/data/funda-koop.sqlite3
POLL_INTERVAL_SECONDS=600
MAX_SEARCH_PAGES=2
NOTIFY_ON_FIRST_RUN=false
TEST_MODE=false
FUNDA_BACKOFF_BASE_SECONDS=60
FUNDA_BACKOFF_MAX_SECONDS=1800
```

`POLL_INTERVAL_SECONDS=600` checks each active search about every 10 minutes.

`MAX_SEARCH_PAGES=2` limits each search to two Funda result pages per normal polling cycle.

Funda failures use exponential backoff starting at 60 seconds and capped at 30 minutes. Backoff is tracked independently per Telegram search.

`TEST_MODE=true` disables live Funda polling and enables the synthetic `/test` command for end-to-end Telegram/filter/notification testing.

## Start

```bash
docker compose up -d --build
docker compose logs -f
```

The Docker image starts exactly one production entry point:

```text
python -u -m app.runner_main
```

## Telegram UX

Send `/start`. New chats first choose:

- 🇳🇱 Nederlands
- 🇬🇧 English

After that, the bot shows an emoji-button interface for location, price, area, rooms, bedrooms, construction year, property type, energy label, radius, monitoring, language and clearing filters.

The commands remain available for power users:

```text
/filters
/status
/language
/price 300000 500000
/sqm 80 150
/rooms 3 6
/bedrooms 2 4
/year 1990 2026
/city Rotterdam+Utrecht
/type house+apartment
/energy A+B+C
/radius 10
/on
/off
/clear
/link
```

## Test mode

Set:

```env
TEST_MODE=true
```

Then use `/test`. Live Funda requests are disabled in this mode. The test data exercises filter matching, notification delivery and duplicate/seen-listing handling.

Return to production with:

```env
TEST_MODE=false
```

## Monitoring behavior

For every active Telegram search, the monitor builds a Funda **koop** search, requests the configured number of pages, tracks seen listings per chat, and sends notifications for new matches.

Failures do not stop the bot. Each search gets its own exponential retry schedule. A successful search resets its failure state and sends a recovery message when it previously failed.

## Project structure

```text
hestia_estates/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── app/
    ├── __init__.py
    ├── bot.py              # Single production Telegram UI
    ├── config.py           # Environment configuration
    ├── db.py               # SQLite storage and migrations
    ├── funda.py            # Funda/pyfunda integration
    ├── notifier.py         # New-listing notifications
    ├── status_notifier.py  # Startup/error/recovery messages
    ├── runtime_status.py   # In-memory search health state
    ├── runner_main.py      # Single production monitor + Telegram entry point
    ├── test_bot.py         # /test handler
    └── test_data.py        # Synthetic listings for test mode
```

## Notes

- The project is intentionally limited to **Funda** and **koop** listings.
- Funda's app-facing endpoints are undocumented and can change.
- Never commit `.env`; it contains your Telegram bot token.
