# Funda Koop Bot v2.0 (Beta)

# **If anybody ever reads this, keep in mind this project is pure AI Slop with 0 development knowledge. It is made and meant for own use**

A Funda-only property monitoring bot for Telegram with an optional embedded Web Dashboard. It searches **Funda koop (buy) listings**, tracks price drops and watched favorites, and sends rich Telegram photo notifications when matching homes appear or drop in price.

The bot runs as a single lightweight Docker container with SQLite (WAL mode) on a unified `asyncio` event loop.

---

## Quick Start (One Command)

**Stable (`main`)** and **Beta v2.0 (`beta`)** are published as **two separate Docker packages** with separate container names, directories, and databases — so you can run **both at the same time** on the same machine (just use a separate Telegram bot token from `@BotFather` for each):

- **Install Beta v2.0** (`ghcr.io/swegu/fundabot_estates_beta:latest`, container `funda-koop-bot-beta`, dir `./fundabot_estates_beta`):
  ```bash
  # Public repo:
  curl -fsSL https://raw.githubusercontent.com/Swegu/fundabot_estates/beta/setup.sh | bash

  # Private repo (using GitHub CLI):
  gh api -H "Accept: application/vnd.github.raw" repos/Swegu/fundabot_estates/contents/setup.sh?ref=beta | bash

  # Private repo (using a Personal Access Token):
  curl -fsSL -H "Authorization: token $GITHUB_TOKEN" https://raw.githubusercontent.com/Swegu/fundabot_estates/beta/setup.sh | bash
  ```
- **Install Stable** (`ghcr.io/swegu/fundabot_estates:latest`, container `funda-koop-bot`, dir `./fundabot_estates`):
  ```bash
  # Public repo:
  curl -fsSL https://raw.githubusercontent.com/Swegu/fundabot_estates/main/setup.sh | bash

  # Private repo (using GitHub CLI):
  gh api -H "Accept: application/vnd.github.raw" repos/Swegu/fundabot_estates/contents/setup.sh?ref=main | bash
  ```

**Before running the command, you only need:**
1. **Docker** with Docker Compose v2 installed (`docker compose version`)
2. A **Telegram Bot Token** — message [`@BotFather`](https://t.me/BotFather) on Telegram, send `/newbot`, and copy the token (create a second bot if running Stable and Beta simultaneously)
3. *(Optional)* Your **Telegram Chat ID** — message [`@userinfobot`](https://t.me/userinfobot) on Telegram if you want to restrict the bot to only your chat(s)

Once the script finishes, open your bot in Telegram and send **`/start`**.

---

## What's New in v2.0

- **Multiple named searches per chat** (`/searches`): create, switch, rename, pause, and delete independent searches (e.g. *Rotterdam Apt* and *Utrecht House*). Existing v1 databases migrate automatically with **zero data loss** into a `Default` search.
- **Async-first scheduler & persistent state**: unified `asyncio` event loop (`python-telegram-bot[job-queue]` + `curl_cffi.requests.AsyncSession`) with backoff and health state persisted in SQLite so schedules survive container restarts.
- **Hybrid price-drop & status tracking**: detects price drops (`📉`) and back-on-market (`🔄`) changes from search result cards at **0 extra HTTP requests**, plus a 6-hour detail refresh exclusively for **⭐ watched favorites**.
- **Rich photo alerts & interactive listing actions**: hero photo cards (`sendPhoto` with automatic text fallback), `[Search Name]` tags, price per m², rooms/bedrooms, energy label, construction year, and inline `[🔗 Funda]` `[🗺 Map]` `[⭐ Watch]` `[👎 Mute]` buttons.
- **Interactive Telegram UI**: one-tap inline pickers for radius, property type (multi-select), energy label (multi-select), and posted-within age, plus `❌ Cancel` buttons, clear confirmations, `/check` on-demand polling, `300k 500k` / `300.000 500.000` shorthand, and auto-registered `/` commands.
- **Quiet hours & daily digest**: mute overnight alerts with `/quiet 22:30 07:30` (queued and delivered in the morning) or switch any search to a daily digest (`/digest 08:00`).
- **Embedded two-way Web Dashboard** (opt-in via `WEB_PORT`): full search filter CRUD, interactive OpenStreetMap/Leaflet map, searchable listings table, price history modal, `⭐`/`👎` toggles, and live per-search scraper health — all inside the same lightweight container.

---

## Manual Setup (Docker Compose)

If you prefer to clone the repository or configure files manually:

```bash
git clone https://github.com/Swegu/fundabot_estates.git
cd fundabot_estates
cp .env.example .env
mkdir -p data && chmod 777 data
```

Edit `.env`:

```env
# Telegram
TELEGRAM_BOT_TOKEN=your_bot_token
ALLOWED_CHAT_IDS=

# Runtime
DB_PATH=/data/funda-koop.sqlite3
POLL_INTERVAL_SECONDS=600
FAVORITES_CHECK_INTERVAL_SECONDS=21600
MAX_SEARCH_PAGES=2
NOTIFY_ON_FIRST_RUN=false
TEST_MODE=false

# Funda failure backoff
FUNDA_BACKOFF_BASE_SECONDS=60
FUNDA_BACKOFF_MAX_SECONDS=1800

# Embedded Web Dashboard (0 = disabled)
WEB_HOST=0.0.0.0
WEB_PORT=0
WEB_PASSWORD=
```

Start the container:

```bash
docker compose up -d
docker compose logs -f
```

To build from source instead of pulling `ghcr.io/swegu/fundabot_estates:latest`:

```bash
docker compose up -d --build
```

### Environment Variables Reference

| Variable | Default | Description |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | *(required)* | Bot token from `@BotFather` |
| `ALLOWED_CHAT_IDS` | *(empty)* | Comma-separated Telegram chat IDs allowed to use the bot & be polled (empty = allow all) |
| `DB_PATH` | `/data/funda-koop.sqlite3` | SQLite database path inside the container |
| `POLL_INTERVAL_SECONDS` | `600` | Seconds between normal polls per active search |
| `FAVORITES_CHECK_INTERVAL_SECONDS` | `21600` | Seconds between detail re-checks for `⭐` watched favorites (default 6h) |
| `MAX_SEARCH_PAGES` | `2` | Funda result pages checked per search cycle (15 listings/page) |
| `NOTIFY_ON_FIRST_RUN` | `false` | If `false`, the first poll silently seeds current listings without spamming alerts |
| `TEST_MODE` | `false` | Disables live Funda polling; `/test` and `/check` run against offline synthetic data |
| `FUNDA_BACKOFF_BASE_SECONDS` | `60` | Initial retry delay on Funda errors (exponential backoff per search) |
| `FUNDA_BACKOFF_MAX_SECONDS` | `1800` | Maximum retry backoff cap (default 30 min) |
| `WEB_HOST` | `0.0.0.0` | Bind address for the embedded Web Dashboard |
| `WEB_PORT` | `0` | Port for the embedded Web Dashboard (`0` = disabled) |
| `WEB_PASSWORD` | *(empty)* | Optional HTTP Basic Auth password for the Web Dashboard (any username) |

---

## Using the Bot in Telegram

1. Send **`/start`** and choose **English** or **Nederlands**.
2. Tap the filter buttons to configure your search:
   - **Radius**, **Property type**, **Energy label**, and **Posted within** use interactive inline pickers.
   - **Price** and other ranges support shorthand like `300k 500k`, `300.000 500.000`, or `0` for no limit.
   - Every prompt includes a **Cancel** button.
3. Tap **Start monitoring** (or send `/on`).
4. Use **🗂 Searches** (`/searches`) to add, switch, rename, or delete additional named searches.
5. On any listing alert, tap:
   - **🔗 Funda** to open the listing
   - **🗺 Map** to open its location in Google Maps
   - **⭐ Watch** to track it for price drops & status changes (view all via `/favorites`)
   - **👎 Mute** to hide further updates for that listing

### All Commands

```text
/start       Open main menu / choose language
/searches    Switch, create, rename, or delete named searches
/filters     Show current search filters
/check       Check Funda immediately for the active search
/favorites   View watched favorites and price changes
/status      Show persisted scraper health, quiet hours & queue status
/quiet       Set quiet hours in UTC (e.g. /quiet 22:30 07:30 or /quiet off)
/digest      Set daily digest delivery time in UTC (e.g. /digest 08:00)
/price       Set price range (e.g. /price 300k 500k)
/sqm         Set living area range (e.g. /sqm 80 150)
/rooms       Set rooms range (e.g. /rooms 3 6)
/bedrooms    Set bedrooms range (e.g. /bedrooms 2 4)
/year        Set construction year range (e.g. /year 1990 2026)
/city        Set cities (e.g. /city Rotterdam+Utrecht)
/type        Set property types (e.g. /type house+apartment)
/energy      Set energy labels (e.g. /energy A+B+C)
/radius      Set search radius in km (0, 1, 2, 5, 10, 15, 30, 50)
/posted      Set posted within days (0, 1, 3, 5, 10, 30)
/on / /off   Start or pause monitoring for the active search
/clear       Clear filters for the active search
/link        Get the exact Funda search URL
/test        Test current filters (offline synthetic data when TEST_MODE=true)
/diagnose    Inspect raw HTTP responses from Funda for troubleshooting
```

---

## Embedded Web Dashboard

When `WEB_PORT` is set (e.g. `WEB_PORT=8080`) and exposed in Docker Compose (`ports: ["8080:8080"]`, handled automatically by `setup.sh`), open `http://<your-host>:8080` in a browser:

- **Listings & Map**: interactive OpenStreetMap/Leaflet map + searchable table with city, price, watched, and muted filters, price history modal, and one-click `⭐`/`👎` toggles.
- **Searches**: full two-way admin UI to create, edit, pause/resume, and delete searches — changes sync live with Telegram.
- **Health**: per-search poll status, last success, next scheduled run, failure counts, and recent errors.

> Set `WEB_PASSWORD` in `.env` whenever exposing the dashboard beyond localhost/VPN.

---

## Upgrading from v1.x

Pull the latest image and restart — your existing SQLite database in `./data/funda-koop.sqlite3` is migrated automatically on startup:

```bash
chmod 777 ./data
docker compose pull
docker compose up -d
```

- Your existing search becomes `Default` under `/searches`.
- All previously seen listings are preserved so you won't receive duplicate alerts.

---

## Test Mode & Troubleshooting

- **Offline testing**: set `TEST_MODE=true` in `.env`, restart, and run `/test` or `/check` in Telegram to verify filters, rich alerts, and duplicate handling without contacting Funda.
- **Funda blocks / HTTP errors**: run `/diagnose` in Telegram to inspect raw HTTP status codes and challenge markers, and check `/status` for exponential backoff schedules.
- **Live logs**: `docker compose logs -f`

---

## Project Structure

```text
fundabot_estates/
├── setup.sh                # One-command interactive installer
├── Dockerfile              # Non-root Python 3.12 container with SQLite HEALTHCHECK
├── docker-compose.yml      # GHCR image + volume configuration
├── pyproject.toml          # Ruff & Pytest configuration
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template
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

## Notes

- The project is intentionally limited to **Funda** and **koop** listings.
- Funda's public HTML structure and bot protections can change over time.
