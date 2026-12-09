# 🏠 Funda Koop Bot

[![CI & Docker](https://github.com/Swegu/fundabot_estates/actions/workflows/docker.yml/badge.svg?branch=main)](https://github.com/Swegu/fundabot_estates/actions/workflows/docker.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ED)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

A self-hosted, Funda-only (**koop / buy**) property monitoring bot for Telegram. Configure your filters directly inside Telegram with guided emoji buttons or slash commands, and get instant notifications when new matching homes appear.

Runs in a **single lightweight Docker container** backed by SQLite (WAL mode).

> [!NOTE]
> *If anybody ever reads this, keep in mind this project started as pure AI slop with 0 development knowledge. It is made and meant for own use.*

---

## ✨ Stable (`main`) vs. Beta v2.0 (`beta`)

Want multi-search, price-drop alerts, watched favorites, photo cards, quiet hours, or a web map dashboard? Try the [`beta`](https://github.com/Swegu/fundabot_estates/tree/beta) branch — it publishes as a separate Docker package so you can run **both Stable and Beta side-by-side**.

| Capability | Stable (`main`) | Beta v2.0 ([`beta`](https://github.com/Swegu/fundabot_estates/tree/beta)) |
| --- | :---: | :---: |
| Guided bilingual Telegram UI (EN / NL) | ✅ | ✅ |
| Inline pickers (radius, type, energy, age) & `300k 500k` shorthand | ✅ | ✅ |
| Skip seen detail pages (minimizes Funda requests) | ✅ | ✅ |
| Rich alerts (price/m², rooms, energy, year, Funda button) | ✅ | ✅ |
| On-demand `/check`, `/status`, `/diagnose`, `ALLOWED_CHAT_IDS` | ✅ | ✅ |
| Multiple named searches per chat (`/searches`) | — | ✅ |
| Async scheduler & persisted SQLite backoff/health state | — | ✅ |
| Hybrid price-drop & back-on-market alerts + `⭐` favorites | — | ✅ |
| Hero photo alerts (`sendPhoto`), `🗺 Map` & `👎 Mute` buttons | — | ✅ |
| Quiet hours (`/quiet`) & daily digest (`/digest`) | — | ✅ |
| Embedded two-way FastAPI Web Dashboard (Leaflet map + CRUD) | — | ✅ |

---

## 🚀 Quick Start (One Command)

Install and start everything with a single interactive command. The script creates the data folder, writes `docker-compose.yml` and `.env` based on your answers, pulls the GHCR image, and starts the container:

### Install Stable (`main`)
```bash
curl -fsSL https://raw.githubusercontent.com/Swegu/fundabot_estates/main/setup.sh | bash
```
- **Image:** `ghcr.io/swegu/fundabot_estates:latest`
- **Container:** `funda-koop-bot` · **Directory:** `./fundabot_estates`

### Install Beta v2.0 (`beta`)
```bash
curl -fsSL https://raw.githubusercontent.com/Swegu/fundabot_estates/beta/setup.sh | bash
```
- **Image:** `ghcr.io/swegu/fundabot_estates_beta:latest`
- **Container:** `funda-koop-bot-beta` · **Directory:** `./fundabot_estates_beta`

### Prerequisites (2-Minute Setup)
1. **Docker** with Compose v2 (`docker compose version`)
2. **Telegram Bot Token** — message [`@BotFather`](https://t.me/BotFather), send `/newbot`, and copy the token *(use a second token if running Stable and Beta simultaneously)*
3. *(Optional)* **Telegram Chat ID** — message [`@userinfobot`](https://t.me/userinfobot) to restrict access via `ALLOWED_CHAT_IDS`

Once the script finishes, open your bot in Telegram and send **`/start`**.

---

## 🔄 How It Works

```mermaid
flowchart LR
    A["Monitor Loop"] -->|"Poll active searches"| B["Funda Search Pages"]
    B -->|"Skip already-seen URLs"| C["Fetch New Detail Pages"]
    C -->|"Parse JSON-LD + metadata"| D[("SQLite WAL DB")]
    D -->|"New match"| E["Telegram Rich Alert + Funda Button"]
```

- **Low-request scraping:** Already-seen listing URLs are skipped before fetching detail pages, cutting steady-state HTTP requests by ~90%+.
- **Resilient backoff:** Funda errors never stop the bot. Each chat tracks its own exponential retry schedule (`60s` up to `30m`) and sends a recovery notice once polling succeeds again.

---

## 📱 Using the Bot in Telegram

1. Send **`/start`** and choose **English** or **Nederlands**.
2. Tap the buttons to set your filters:
   - **Radius**, **Property type**, **Energy label**, and **Posted within** use one-tap inline pickers.
   - Ranges accept shorthand like `300k 500k`, `300.000 500.000`, or `0` for no limit.
   - Every prompt has a **Cancel** button, and clearing filters asks for confirmation.
3. Tap **Start monitoring** (`/on`), or run an instant poll with **🔄 Check now** (`/check`).

<details>
<summary><strong>Full Telegram Command Reference</strong></summary>

| Command | Description | Example |
| --- | --- | --- |
| `/start` | Open main menu / choose language | `/start` |
| `/filters` | Show current search filters | `/filters` |
| `/check` | Check Funda immediately for new listings | `/check` |
| `/status` | Show live monitoring health & next poll | `/status` |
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
| `/on` / `/off` | Enable or stop monitoring | `/on` |
| `/clear` | Clear all filters | `/clear` |
| `/link` | Print the generated Funda search URL | `/link` |
| `/language` | Switch language (EN / NL) | `/language` |
| `/test` | Test filters (offline synthetic data when `TEST_MODE=true`) | `/test` |
| `/diagnose` | Inspect raw HTTP status & bot-block markers from Funda | `/diagnose` |

</details>

---

## ⚙️ Manual Docker Compose & Configuration

```bash
git clone https://github.com/Swegu/fundabot_estates.git
cd fundabot_estates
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
| `DB_PATH` | `/data/funda-koop.sqlite3` | SQLite database path inside the container |
| `POLL_INTERVAL_SECONDS` | `600` | Seconds between normal polling cycles |
| `MAX_SEARCH_PAGES` | `2` | Funda result pages checked per cycle (15 listings/page) |
| `NOTIFY_ON_FIRST_RUN` | `false` | When `false`, the first poll silently seeds seen listings without spamming |
| `TEST_MODE` | `false` | Disables live Funda polling; `/test` & `/check` use offline synthetic data |
| `FUNDA_BACKOFF_BASE_SECONDS` | `60` | Initial exponential backoff delay on Funda errors |
| `FUNDA_BACKOFF_MAX_SECONDS` | `1800` | Maximum backoff cap (30 min) |

</details>

---

## 🧪 Test Mode & Troubleshooting

- **Offline testing:** Set `TEST_MODE=true` in `.env`, restart, and run `/test` or `/check` in Telegram to verify filters and notifications without contacting Funda.
- **Funda HTTP / bot blocks:** Run `/diagnose` in Telegram to inspect raw HTTP responses and `/status` for backoff timers.
- **Live logs:** `docker compose logs -f`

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
│   ├── bot.py              # Telegram UI, inline pickers & commands
│   ├── config.py           # Validated environment config
│   ├── db.py               # SQLite storage & migrations
│   ├── funda.py            # Funda website scraper
│   ├── notifier.py         # Rich listing notifications
│   ├── runner_main.py      # Production monitor + Telegram entry point
│   ├── status_notifier.py  # Startup/error/recovery notifications
│   ├── runtime_status.py   # In-memory search health state
│   ├── test_bot.py         # /test and /diagnose handlers
│   └── test_data.py        # Offline synthetic listings
└── tests/                  # Offline pytest unit test suite
```

</details>

---

> **Disclaimer:** This project is intentionally limited to **Funda koop** listings. Funda's public HTML structure and bot protections can change without notice.
