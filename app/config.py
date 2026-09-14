import os


class Config:
    # Telegram
    TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]

    # Runtime
    DB_PATH = os.environ.get("DB_PATH", "/data/funda-koop.sqlite3")
    POLL_INTERVAL_SECONDS = int(os.environ.get("POLL_INTERVAL_SECONDS", "300"))
    NOTIFY_ON_FIRST_RUN = os.environ.get("NOTIFY_ON_FIRST_RUN", "false").lower() == "true"
    MAX_SEARCH_PAGES = int(os.environ.get("MAX_SEARCH_PAGES", "3"))
    TEST_MODE = os.environ.get("TEST_MODE", "false").lower() == "true"
