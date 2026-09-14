import logging
import threading
import time

from app import db, funda, notifier
from app.bot_v2 import build_application
from app.config import Config
from app.test_bot import register as register_test_handler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("runner")


def monitor(cfg):
    first_run = not db.is_seeded(cfg.DB_PATH)
    while True:
        searches = db.get_active_searches(cfg.DB_PATH)
        searches = [s for s in searches if s.get("language") in ("nl", "en")]
        if not searches:
            logger.info("No active Telegram searches")
        for search in searches:
            try:
                listings = funda.search(search, cfg.MAX_SEARCH_PAGES)
                logger.info("Chat %s: %d Funda results", search["chat_id"], len(listings))
                for listing in listings:
                    if not db.is_new_for_search(cfg.DB_PATH, search["chat_id"], listing["url"]):
                        continue
                    db.mark_search_seen(cfg.DB_PATH, search["chat_id"], listing["url"])
                    if db.is_new(cfg.DB_PATH, listing["url"]):
                        db.mark_seen(cfg.DB_PATH, listing)
                    if not first_run or cfg.NOTIFY_ON_FIRST_RUN:
                        notifier.send(cfg, listing, chat_id=search["chat_id"], language=search["language"])
            except Exception:
                logger.exception("Search failed for chat %s", search["chat_id"])
        first_run = False
        time.sleep(cfg.POLL_INTERVAL_SECONDS)


def main():
    cfg = Config()
    db.init(cfg.DB_PATH)
    app = build_application(cfg)
    if cfg.TEST_MODE:
        register_test_handler(app)
        logger.info("Telegram test mode enabled: Funda polling disabled; /test is available")
    else:
        threading.Thread(target=monitor, args=(cfg,), daemon=True, name="funda-monitor").start()
        logger.info("Funda monitor started")
    logger.info("Starting Telegram bot")
    app.run_polling()


if __name__ == "__main__":
    main()
