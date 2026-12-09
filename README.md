# Funda Koop Bot v2.0

# **If anybody ever reads this, keep in mind this project is pure AI Slop with 0 development knowledge. It is made and meant for own use**

A Funda-only property monitoring bot for Telegram with an optional embedded Web Dashboard. It searches **Funda koop (buy) listings**, tracks price drops and watched favorites, and sends rich Telegram notifications when matching homes appear or drop in price.

The bot runs as a single lightweight Docker container with SQLite (WAL mode) on a unified `asyncio` event loop.

## What's New in v2.0

- **Multiple named searches per chat** (`/searches`) with seamless zero-data-loss migration of existing v1 databases into `Default`
- **Async-first scheduler & persistent backoff state** in SQLite (`JobQueue` + `curl_cffi.requests.AsyncSession`) that survives container restarts
- **Hybrid price-drop & status tracking**: detects price drops and back-on-market changes from search result cards at **0 extra requests**, plus periodic detail re-checks (every 6h) for **⭐ watched favorites**
- **Rich photo alerts & interactive buttons**: hero photo cards (`sendPhoto` with text fallback), `[Search Name]` tags, price/m², rooms/bedrooms, energy label, construction year, and inline `[🔗 Funda]` `[🗺 Map]` `[⭐ Watch]` `[👎 Mute]` buttons
- **Quiet hours & daily digest**: `/quiet 22:30 07:30`, `/digest 08:00`, and per-search instant vs. digest delivery toggle
- **Embedded two-way Web Dashboard** (opt-in via `WEB_PORT`): full search filter CRUD, interactive OpenStreetMap/Leaflet map, searchable listings table, price history timeline, favorites/muted management, and live scraper health

## Configure `.env`

```env
TELEGRAM_BOT_TOKEN=your_bot_token
ALLOWED_CHAT_IDS=
DB_PATH=/data/funda-koop.sqlite3
POLL_INTERVAL_SECONDS=600
FAVORITES_CHECK_INTERVAL_SECONDS=21600
MAX_SEARCH_PAGES=2
NOTIFY_ON_FIRST_RUN=false
TEST_MODE=false
FUNDA_BACKOFF_BASE_SECONDS=60
FUNDA_BACKOFF_MAX_SECONDS=1800

# Optional Embedded Web Dashboard (0 = disabled)
WEB_HOST=0.0.0.0
WEB_PORT=0
WEB_PASSWORD=
```

## Start

```bash
docker compose up -d --build
docker compose logs -f
```

To enable the Web Dashboard, set `WEB_PORT=8080` and `WEB_PASSWORD=your_password` in `.env` and uncomment the `ports:` mapping in `docker-compose.yml`.

## Telegram Commands

```text
/start       Open main menu / choose language
/searches    Switch, create, rename, or delete named searches
/filters     Show current search filters
/check       Check Funda now for the active search
/favorites   View watched favorites and price changes
/status      Show persisted scraper health & queue status
/quiet       Set quiet hours (e.g. /quiet 22:30 07:30 or /quiet off)
/digest      Set daily digest delivery time (e.g. /digest 08:00)
/price       Set price range (supports 300k 500k or 300.000 500.000)
/sqm         Set living area range
/rooms       Set rooms range
/bedrooms    Set bedrooms range
/year        Set construction year range
/city        Set cities (e.g. /city Rotterdam+Utrecht)
/type        Set property types (e.g. /type house+apartment)
/energy      Set energy labels (e.g. /energy A+B+C)
/radius      Set search radius in km
/posted      Set posted within days
/on / /off   Start or pause monitoring for the active search
/clear       Clear filters for the active search
/link        Get Funda search URL
/test        Test current filters (offline synthetic data in TEST_MODE=true)
/diagnose    Inspect raw HTTP responses from Funda
```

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
│   ├── bot.py              # Telegram UI, multi-search switcher, interactive actions
│   ├── config.py           # Environment configuration
│   ├── db.py               # SQLite v2 schema, v1->v2 migration, CRUD & history
│   ├── funda.py            # Async & sync Funda website scraping + card parsing
│   ├── notifier.py         # Hero photo alerts, price-drop cards, action buttons
│   ├── status_notifier.py  # Startup/error/recovery messages
│   ├── runtime_status.py   # In-memory health mirror
│   ├── runner_main.py      # Async JobQueue scheduler + embedded web server
│   ├── web.py              # Opt-in FastAPI two-way admin REST API
│   ├── dashboard.html      # Single-file Leaflet map & admin UI
│   ├── test_bot.py         # /test and /diagnose handlers
│   └── test_data.py        # Synthetic listings for test mode
└── tests/                  # Offline pytest unit test suite
```
