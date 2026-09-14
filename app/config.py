import json
import os


def _env_json(name: str, default: dict) -> dict:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return json.loads(raw)


class Config:
    # Funda request captured from the browser.
    QUERY_URL = os.environ["FUNDA_QUERY_URL"]
    QUERY_METHOD = os.environ.get("FUNDA_METHOD", "POST").upper()
    HEADERS = _env_json("FUNDA_HEADERS", {})
    POST_DATA = _env_json("FUNDA_POST_DATA", {})

    # Legacy/global fallback filters. Telegram searches are stored in SQLite.
    MIN_PRICE = int(os.environ.get("MIN_PRICE", "0"))
    MAX_PRICE = int(os.environ.get("MAX_PRICE", "0"))
    MIN_SQM = int(os.environ.get("MIN_SQM", "0"))
    CITIES = [x.strip().lower() for x in os.environ.get("CITIES", "").split(",") if x.strip()]

    # Telegram
    TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
    TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

    # Runtime
    DB_PATH = os.environ.get("DB_PATH", "/data/funda-koop.sqlite3")
    POLL_INTERVAL_SECONDS = int(os.environ.get("POLL_INTERVAL_SECONDS", "300"))
    NOTIFY_ON_FIRST_RUN = os.environ.get("NOTIFY_ON_FIRST_RUN", "false").lower() == "true"
