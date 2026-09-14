import logging
import threading
import time
from dataclasses import dataclass

from app import db, funda, notifier
from app.bot_v2 import build_application
from app.config import Config
from app.test_bot import register as register_test_handler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("runner")


@dataclass
class SearchState:
    failures: int = 0
    next_run: float = 0.0

    def schedule_success(self, now: float, interval: int) -> None:
        self.failures = 0
        self.next_run = now + interval

    def schedule_failure(self, now: float, base_seconds: int, max_seconds: int) -> int:
        self.failures += 1
        delay = min(base_seconds * (2 ** (self.failures - 1)), max_seconds)
        self.next_run = now + delay
        return delay


def monitor(cfg):
    first_run = not db.is_seeded(cfg.DB_PATH)
    states = {}

    while True:
        now = time.monotonic()
        searches = db.get_active_searches(cfg.DB_PATH)
        searches = [s for s in searches if s.get("language") in ("nl", "en")]

        if not searches:
            logger.info("No active Telegram searches")
            time.sleep(cfg.POLL_INTERVAL_SECONDS)
            continue

        active_ids = set()
        next_wakeup = now + cfg.POLL_INTERVAL_SECONDS

        for search in searches:
            chat_id = search["chat_id"]
            active_ids.add(chat_id)
            state = states.setdefault(chat_id, SearchState())

            if state.next_run == 0.0:
                state.next_run = now

            if now < state.next_run:
                next_wakeup = min(next_wakeup, state.next_run)
                continue

            try:
                listings = funda.search(search, cfg.MAX_SEARCH_PAGES)
                state.schedule_success(time.monotonic(), cfg.POLL_INTERVAL_SECONDS)
                logger.info("Chat %s: Funda search succeeded (%d results)", chat_id, len(listings))

                for listing in listings:
                    if not db.is_new_for_search(cfg.DB_PATH, chat_id, listing["url"]):
                        continue
                    db.mark_search_seen(cfg.DB_PATH, chat_id, listing["url"])
                    if db.is_new(cfg.DB_PATH, listing["url"]):
                        db.mark_seen(cfg.DB_PATH, listing)
                    if not first_run or cfg.NOTIFY_ON_FIRST_RUN:
                        notifier.send(cfg, listing, chat_id=chat_id, language=search["language"])
            except Exception as exc:
                delay = state.schedule_failure(
                    time.monotonic(),
                    cfg.FUNDA_BACKOFF_BASE_SECONDS,
                    cfg.FUNDA_BACKOFF_MAX_SECONDS,
                )
                logger.warning(
                    "Funda search failed for chat %s (%s). Retrying in %s seconds (failure #%s)",
                    chat_id,
                    exc,
                    delay,
                    state.failures,
                    exc_info=True,
                )

            next_wakeup = min(next_wakeup, state.next_run)

        for chat_id in list(states):
            if chat_id not in active_ids:
                del states[chat_id]

        first_run = False
        sleep_for = max(1.0, next_wakeup - time.monotonic())
        time.sleep(min(sleep_for, cfg.POLL_INTERVAL_SECONDS))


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
