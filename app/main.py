import logging
import threading
import time

from app import db, funda, notifier
from app.bot import build_application
from app.config import Config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("main")


def run_once(cfg: Config, first_run: bool) -> None:
    listings = funda.parse(funda.fetch(cfg))
    matched = [l for l in listings if funda.passes_filters(cfg, l)]
    logger.info("Fetched %d listings, %d pass legacy/global filters", len(listings), len(matched))

    for listing in matched:
        if db.is_new(cfg.DB_PATH, listing["url"]):
            db.mark_seen(cfg.DB_PATH, listing)
            if not first_run or cfg.NOTIFY_ON_FIRST_RUN:
                for search in db.get_active_searches(cfg.DB_PATH):
                    if _matches_search(listing, search):
                        notifier.send(cfg, listing, chat_id=search["chat_id"])


def _matches_search(listing: dict, search: dict) -> bool:
    if search["min_price"] and listing["price"] < search["min_price"]:
        return False
    if search["max_price"] and listing["price"] > search["max_price"]:
        return False
    if search["min_sqm"] and listing["sqm"] != -1 and listing["sqm"] < search["min_sqm"]:
        return False
    if search["cities"] and listing["city"].lower() not in search["cities"]:
        return False
    return True


def monitor(cfg: Config) -> None:
    first_run = not db.is_seeded(cfg.DB_PATH)
    while True:
        try:
            run_once(cfg, first_run)
            first_run = False
        except Exception:
            logger.exception("Scrape cycle failed, will retry next interval")
        time.sleep(cfg.POLL_INTERVAL_SECONDS)


def main() -> None:
    cfg = Config()
    db.init(cfg.DB_PATH)

    threading.Thread(target=monitor, args=(cfg,), daemon=True, name="funda-monitor").start()
    logger.info("Starting Telegram bot")
    application = build_application(cfg)
    application.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
