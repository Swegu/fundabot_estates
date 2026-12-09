# 🏠 Funda Koop Bot — v2.0 (Beta)

[![CI & Docker](https://github.com/Swegu/fundabot_estates/actions/workflows/docker.yml/badge.svg?branch=beta)](https://github.com/Swegu/fundabot_estates/actions/workflows/docker.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ED)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A self-hosted, Funda-only (**koop / buy**) property monitoring bot for Telegram — now with **multi-search support**, **hybrid price-drop & favorites tracking**, **rich photo alerts**, **quiet hours / daily digest**, and an **optional embedded two-way Web Dashboard**.

Runs in a **single lightweight Docker container** (`<150 MB` RAM) backed by SQLite (WAL mode) on a unified `asyncio` event loop.

> [!NOTE]
> *If anybody ever reads this, keep in mind this project started as pure AI slop with 0 development knowledge. It is made and meant for own use.*

---

## ✨ Highlights

| Capability | Stable (`main`) | Beta v2.0 (`beta`) |
| --- | :---: | :---: |
| Guided bilingual Telegram UI (EN / NL) | ✅ | ✅ |
| Inline pickers (radius, type, energy, age) & `300k 500k` shorthand | ✅ | ✅ |
| Skip seen detail pages (minimizes Funda requests) | ✅ | ✅ |
| Rich listing alerts (price/m², rooms, energy, year, Funda button) | ✅ | ✅ |
| **Multiple named searches per chat** (`/searches`) | — | ✅ |
| **Async scheduler & persisted SQLite backoff/health state** | — | ✅ |
| **Hybrid price-drop & back-on-market tracking** (0 extra card requests) | — | ✅ |
| **⭐ Watch favorites** (6h detail re-checks) & **👎 Mute** buttons | — | ✅ |
| **Hero photo alerts** (`sendPhoto` + `🗺 Map` link) | — | ✅ |
| **Quiet hours** (`/quiet`) & **daily digest** (`/digest`) | — | ✅ |
| **Embedded two-way FastAPI Web Dashboard** (Leaflet map + CRUD) | — | ✅ |

---

## 🚀 Quick Start (One Command)

**Stable (`main`)** and **Beta v2.0 (`beta`)** publish to **separate GHCR packages**, container names, folders, and SQLite databases — so you can run **both side-by-side** on the same host (just create a second Telegram bot token for Beta).

### Install Beta v2.0 (`beta`)
```bash
curl -fsSL https://raw.githubusercontent.com/Swegu/fundabot_estates/beta/setup.sh | bash
```
- **Image:** `ghcr.io/swegu/fundabot_estates_beta:latest`
- **Container:** `funda-koop-bot-beta` · **Directory:** `./fundabot_estates_beta`

### Install Stable (`main`)
```bash
curl -fsSL https://raw.githubusercontent.com/Swegu/fundabot_estates/main/setup.sh | bash
```
- **Image:** `ghcr.io/swegu/fundabot_estates:latest`
- **Container:** `funda-koop-bot` · **Directory:** `./fundabot_estates`

### Prerequisites (2-Minute Setup)
1. **Docker** with Compose v2 (`docker compose version`)
2. **Telegram Bot Token** — message [`@BotFather`](https://t.me/BotFather), send `/newbot`, and copy the token *(use a separate token if running Stable and Beta simultaneously)*
3. *(Optional)* **Telegram Chat ID** — message [`@userinfobot`](https://t.me/userinfobot) to lock the bot down to your chat(s) via `ALLOWED_CHAT_IDS`

When `setup.sh` finishes, open your bot in Telegram and send **`/start`**.

---

## 🔄 How It Works

```mermaid
flowchart LR
    A["Async JobQueue Scheduler"] -->|"Poll active searches"| B["Funda Search Pages"]
    B -->|"Card price/status check (0 extra reqs)"| C["Price-Drop / Status Alerts"]
    B -->|"Skip already-seen URLs"| D["Fetch New Detail Pages"]
    D --> E[("SQLite WAL DB")]
    C --> E
    E -->|"Instant or Quiet/Digest Queue"| F["Telegram Photo Alerts + Actions"]
    E <-->|"Two-Way Sync"| G["Optional FastAPI Web Dashboard"]
```

- **Low-request scraping:** Already-seen URLs are skipped before fetching detail pages. Price drops and status changes are detected directly from search result cards, while `⭐` watched favorites receive a dedicated detail refresh every 6 hours.
- **Resilient backoff:** Funda errors never crash the bot. Each search tracks its own exponential backoff schedule in SQLite (`search_state`) so retries and `/status` survive restarts.

---

## 📱 Using the Bot in Telegram

1. Send **`/start`** and pick **English** or **Nederlands**.
2. Configure your filters with the inline button menu:
   - **Radius**, **Property type**, **Energy label**, and **Posted within** use one-tap inline pickers.
   - Numeric ranges support shorthand such as `300k 500k`, `300.000 500.000`, or `0` for no limit.
   - Every prompt includes a **Cancel** button, and clearing filters asks for confirmation.
3. Tap **Start monitoring** (`/on`) or run an immediate check with **🔄 Check now** (`/check`).
4. Manage multiple profiles under **🗂 Searches** (`/searches`).
5. Act directly on any listing alert:
   - **🔗 Funda** — open the listing
   - **🗺 Map** — open the address/coordinates in Google Maps
   - **⭐ Watch** — follow for price drops & status changes (`/favorites`)
   - **👎 Mute** — hide future updates for that listing

<details>
<summary><strong>Full Telegram Command Reference</strong></summary>

| Command | Description | Example |
| --- | --- | --- |
| `/start` | Open main menu / choose language | `/start` |
| `/searches` | Switch, create, rename, or delete named searches | `/searches` |
| `/filters` | Show current search filters | `/filters` |
| `/check` | Poll Funda immediately for the active search | `/check` |
| `/favorites` | View watched favorites & price changes | `/favorites` |
| `/status` | Show persisted scraper health, quiet hours & queue | `/status` |
| `/quiet` | Set quiet hours (UTC) or disable | `/quiet 22:30 07:30` / `/quiet off` |
| `/digest` | Set daily digest time (UTC) | `/digest 08:00` |
| `/city` | Set one or more cities | `/city Rotterdam+Utrecht` |
| `/price` | Set price range (`k` and `.` supported) | `/price 300k 500k` |
| `/sqm` | Set living area range (m²) | `/sqm 80 150` |
| `/rooms` | Set total rooms range | `/rooms 3 6` |
| `/bedrooms` | Set bedrooms range | `/bedrooms 2 4` |
| `/year` | Set construction year range | `/year 1990 2026` |
| `/type` | Set property types | `/type house+apartment` |
| `/energy` | Set energy labels | `/energy A+B+C` |
| `/radius` | Set radius in km (`0, 1, 2, 5, 10, 15, 30, 50`) | `/radius 10` |
| `/posted` | Set posted within days (`0, 1, 3, 5, 10, 30`) | `/posted 3` |
| `/on` / `/off` | Enable or pause monitoring for active search | `/on` |
| `/clear` | Clear all filters for active search | `/clear` |
| `/link` | Print the generated Funda search URL | `/link` |
| `/test` | Test filters (offline synthetic data in `TEST_MODE=true`) | `/test` |
| `/diagnose` | Inspect raw HTTP status & bot-block markers from Funda | `/diagnose` |

</details>

---

## 🌐 Embedded Web Dashboard (Optional)

Enable the built-in FastAPI dashboard by setting `WEB_PORT=8080` and `WEB_PASSWORD=your_password` in `.env` and exposing port `8080` (done automatically by `setup.sh`):

- **Listings & Map:** Interactive OpenStreetMap/Leaflet map + searchable table (filter by city, max price, watched, muted), price history modal, and one-click `⭐`/`👎` toggles.
- **Searches (Two-Way Admin):** Create, edit, pause/resume, and delete searches — changes sync live with Telegram.
- **Health:** Per-search poll timestamps, backoff counts, queued alerts, and recent errors.

> [!TIP]
> Always set `WEB_PASSWORD` (HTTP Basic Auth) if exposing `WEB_PORT` beyond localhost or a private VPN/Tailscale network.

---

## ⚙️ Manual Docker Compose & Configuration

```bash
git clone -b beta https://github.com/Swegu/fundabot_estates.git fundabot_estates_beta
cd fundabot_estates_beta
cp .env.example .env
mkdir -p data && chmod 777 data
# Edit .env with your TELEGRAM_BOT_TOKEN
docker compose up -d
docker compose logs -f
```

<details>
<summary><strong>Environment Variables Reference</strong></summary>

| Variable | Default | Description |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | *(required)* | Bot token from `@BotFather` |
| `ALLOWED_CHAT_IDS` | *(empty)* | Comma-separated Telegram chat IDs allowed to interact & poll (`empty` = allow all) |
| `DB_PATH` | `/data/funda-koop.sqlite3` | SQLite database file path inside the container |
| `POLL_INTERVAL_SECONDS` | `600` | Seconds between normal polls per active search |
| `FAVORITES_CHECK_INTERVAL_SECONDS` | `21600` | Seconds between detail refreshes for `⭐` watched favorites (6h) |
| `MAX_SEARCH_PAGES` | `2` | Funda result pages checked per cycle (15 listings/page) |
| `NOTIFY_ON_FIRST_RUN` | `false` | When `false`, the first poll silently seeds seen listings without spamming |
| `TEST_MODE` | `false` | Disables live Funda polling; `/test` & `/check` use offline synthetic data |
| `FUNDA_BACKOFF_BASE_SECONDS` | `60` | Initial exponential backoff delay on Funda errors |
| `FUNDA_BACKOFF_MAX_SECONDS` | `1800` | Maximum backoff cap (30 min) |
| `WEB_HOST` | `0.0.0.0` | Web Dashboard bind host |
| `WEB_PORT` | `0` | Web Dashboard port (`0` = disabled) |
| `WEB_PASSWORD` | *(empty)* | Optional HTTP Basic Auth password for the Web Dashboard |

</details>

---

## ⬆️ Upgrading from v1.x & Troubleshooting

### Upgrading from v1.x
Your existing SQLite database in `./data/` migrates automatically on first v2.0 startup with **zero data loss** — your existing search becomes `Default` under `/searches`, and all seen listings are preserved.

```bash
chmod 777 ./data
docker compose pull && docker compose up -d
```

### Troubleshooting
- **Verify filters offline:** Set `TEST_MODE=true`, restart, and run `/test` or `/check`.
- **Funda HTTP / bot blocks:** Run `/diagnose` in Telegram to inspect raw HTTP responses and check `/status` for backoff timers.
- **Container logs:** `docker compose logs -f`

---

## 🛠️ Development & Testing

```bash
pip install -r requirements.txt pytest ruff
ruff check app tests
pytest -v
```

<details>
<summary><strong>Project Structure</strong></summary>

```text
fundabot_estates/
├── setup.sh                # Self-contained one-command interactive installer
├── Dockerfile              # Non-root Python 3.12 container with SQLite HEALTHCHECK
├── docker-compose.yml      # GHCR package + volume definition
├── pyproject.toml          # Ruff & Pytest config
├── requirements.txt        # Python dependencies
├── .env.example            # Configuration template
├── app/
│   ├── bot.py              # Telegram UI, multi-search switcher, inline pickers & actions
│   ├── config.py           # Validated environment config
│   ├── db.py               # SQLite v2 schema, v1->v2 migration, CRUD & price history
│   ├── funda.py            # Async & sync Funda scraper + card-level parser
│   ├── notifier.py         # Hero photo alerts, price-drop cards & action buttons
│   ├── runner_main.py      # Async JobQueue scheduler + embedded web server lifecycle
│   ├── web.py              # Opt-in FastAPI two-way admin API
│   ├── dashboard.html      # Single-file Leaflet map & admin UI
│   ├── status_notifier.py  # Startup/error/recovery notifications
│   ├── runtime_status.py   # In-memory health mirror
│   ├── test_bot.py         # /test and /diagnose handlers
│   └── test_data.py        # Offline synthetic listings
└── tests/                  # Offline pytest + FastAPI TestClient suite
```

</details>

---

> **Disclaimer:** This project is intentionally limited to **Funda koop** listings. Funda's public HTML structure and bot protections can change without notice.
