# Funda Koop Bot

Production Telegram bot for monitoring Funda koop listings.

Features: Dutch/English UI, per-chat filters, Funda location/radius/price/area/rooms/bedrooms/year/type/energy/publication filters, SQLite persistence, direct listing links, and retry backoff.

## Configuration

Create `.env` from `.env.example` and set `TELEGRAM_BOT_TOKEN`.

```env
TELEGRAM_BOT_TOKEN=replace_me
DB_PATH=/data/funda-koop.sqlite3
POLL_INTERVAL_SECONDS=600
MAX_SEARCH_PAGES=2
NOTIFY_ON_FIRST_RUN=false
FUNDA_BACKOFF_BASE_SECONDS=60
FUNDA_BACKOFF_MAX_SECONDS=1800
```

## Run

```bash
docker compose up -d --build
docker compose logs -f
```

The container runs `python -u -m app.main`.

## Telegram commands

```text
/start
/help
/filters
/status
/city Rotterdam+Utrecht
/price 250000 500000
/sqm 80 150
/rooms 3 6
/bedrooms 2 4
/year 1990 2026
/type house+apartment
/energy A+B+C
/radius 5
/posted 3
/on
/off
/clear
/link
```

The button interface is the normal configuration method.

## Project structure

```text
hestia_estates/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── app/
    ├── __init__.py
    ├── bot.py
    ├── config.py
    ├── db.py
    ├── funda.py
    ├── notifier.py
    ├── runtime_status.py
    ├── status_notifier.py
    └── main.py
```

Development/test bots, experimental versions and debug scripts are intentionally excluded from `main`.
