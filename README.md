# Funda Koop Bot

A Funda-only property monitoring bot for Telegram. It searches **Funda koop (buy) listings** and sends a Telegram notification when a new matching listing appears.

The bot runs as one Docker container with SQLite. Search settings are stored in SQLite and are controlled from Telegram, so you can change filters without rebuilding or restarting the container.

The search client uses Funda's app-facing JSON API through `pyfunda`; supported filters include location, price, living area, rooms, bedrooms, property type, energy label, construction year and radius. Funda does not provide a public developer API, so this integration relies on undocumented app-facing endpoints. citeturn0search2turn2view0

## 1. What you need

- Docker and Docker Compose
- A Telegram account
- A Telegram bot token from BotFather

No Funda request needs to be captured manually anymore.

## 2. Get a Telegram bot

1. Open Telegram and message **@BotFather**.
2. Send `/newbot`.
3. Choose a name and username.
4. Copy the token BotFather gives you.
5. Start a conversation with the new bot and send `/start`.

Keep the bot token private and do not commit `.env` to Git.

## 3. Configure `.env`

Copy the example file:

```bash
cp .env.example .env
```

Edit `.env`:

```env
TELEGRAM_BOT_TOKEN=your_bot_token
DB_PATH=/data/funda-koop.sqlite3
POLL_INTERVAL_SECONDS=300
MAX_SEARCH_PAGES=3
NOTIFY_ON_FIRST_RUN=false
```

`POLL_INTERVAL_SECONDS=300` checks each active search every 5 minutes.

`MAX_SEARCH_PAGES=3` means each search checks up to three Funda result pages per polling cycle.

`NOTIFY_ON_FIRST_RUN=false` is recommended. The first scan records the current results for each search without sending notifications.

## 4. Start the bot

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

The SQLite database is stored in `./data/funda-koop.sqlite3`, so seen-listing history survives container restarts and rebuilds.

## 5. Configure your Funda search from Telegram

Open your bot and send:

```text
/start
```

Then use the commands below.

### Location

```text
/city Rotterdam
```

Multiple locations can be entered with `+`:

```text
/city Rotterdam+Utrecht+Den Haag
```

Clear the location filter with:

```text
/city
```

### Price

```text
/price 300000 500000
```

This means €300,000 minimum and €500,000 maximum.

Use `0` for no limit:

```text
/price 0 500000
/price 300000 0
```

### Living area

```text
/sqm 80 150
```

### Rooms

```text
/rooms 3 6
```

### Bedrooms

```text
/bedrooms 2 4
```

### Construction year

```text
/year 1990 2026
```

### Property type

```text
/type house+apartment
```

### Energy label

```text
/energy A+B+C
```

### Radius

```text
/radius 10
```

Supported radius values are `1`, `2`, `5`, `10`, `15`, `30` and `50` km. Radius searches require exactly one location.

### Monitoring

Enable monitoring:

```text
/on
```

Disable it:

```text
/off
```

### View current filters

```text
/filters
```

or:

```text
/status
```

### Clear all filters

```text
/clear
```

### Funda link

```text
/link
```

This gives you a human-facing Funda search URL for the configured location. The monitor itself uses the API search generated from your stored filters.

## 6. Example search

For example, to monitor houses in Rotterdam and Utrecht between €300k and €500k, at least 80 m², at least 3 rooms and energy label A/B/C:

```text
/city Rotterdam+Utrecht
/price 300000 500000
/sqm 80 0
/rooms 3 0
/type house
/energy A+B+C
/on
```

Then run:

```text
/filters
```

to verify the configuration.

## 7. How monitoring works

For every active Telegram search, the monitor:

1. Builds a Funda **koop** search from the stored Telegram filters.
2. Requests the configured number of result pages.
3. Orders results by newest listing first.
4. Checks the listing against that Telegram chat's own seen-list.
5. Sends a notification when that chat has not seen the listing before.
6. Stores the listing globally as well for database/history purposes.

Seen state is tracked **per Telegram search**, so if two users have different searches, the same newly listed property can correctly notify both users when it matches both searches.

Funda's current search interface supports filters such as location, price, living area, rooms, bedrooms and other detailed filters; the bot maps these into the Funda search client. citeturn0search0turn2view0

## 8. Multiple Telegram users

Searches are stored by Telegram chat ID. Different users/chats can therefore have different filters while using the same container.

For example:

```text
Chat A → Rotterdam → €300k–€500k → 80 m²+
Chat B → Utrecht → €400k–€650k → 100 m²+
```

Each chat only receives notifications for its own search.

## 9. Troubleshooting

### Bot does not respond

Check:

```bash
docker compose logs -f
```

Make sure `TELEGRAM_BOT_TOKEN` is correct and that the container is running.

### Funda searches fail

Check the Docker logs for the exact Funda error. Funda's app-facing endpoints are undocumented and can change. The project keeps the Funda integration behind `app/funda.py` so it can be updated independently if the endpoint or response format changes. citeturn0search2

### Existing listings generate many notifications

Keep:

```env
NOTIFY_ON_FIRST_RUN=false
```

The first scan records the current results without notifying you.

### Reset all seen listings

Stop the container and remove the database:

```bash
docker compose down
rm -f ./data/funda-koop.sqlite3
docker compose up -d --build
```

The next startup will treat the current Funda results as the initial seed.

## Project structure

```text
hestia_estates/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── app/
    ├── bot.py        # Older Telegram implementation
    ├── bot_v2.py     # Current Telegram commands and filter UI
    ├── config.py     # Environment configuration
    ├── db.py         # SQLite storage and migrations
    ├── funda.py      # Dynamic Funda search client
    ├── main.py       # Older monitor implementation
    ├── notifier.py   # Telegram notifications
    ├── runner.py     # Earlier dynamic monitor
    └── runner_v2.py  # Current monitor + Telegram application
```

## Notes

- The project is intentionally limited to **Funda** and **koop** listings.
- Funda has no public developer API; the current implementation uses app-facing JSON endpoints documented by the open-source `pyfunda` project. citeturn0search2turn2view0
- Funda can change these undocumented endpoints at any time.
- Never commit `.env`; it contains your Telegram bot token.
