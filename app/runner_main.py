import logging
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app import db, funda, notifier, runtime_status, status_notifier
from app.bot import build_application
from app.config import Config
from app.test_bot import register as register_test_handler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("runner")


@dataclass
class SearchState:
    failures: int = 0
    next_run: float = 0.0
    was_failing: bool = False

    def schedule_success(self, now: float, interval: int) -> None:
        self.failures = 0
        self.next_run = now + interval

    def schedule_failure(self, now: float, base_seconds: int, max_seconds: int) -> int:
        self.failures += 1
        delay = min(base_seconds * (2 ** (self.failures - 1)), max_seconds)
        self.next_run = now + delay
        return delay


def _next_run_wall(seconds: int) -> datetime:
    return datetime.now(UTC) + timedelta(seconds=seconds)


def _format_delay(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} seconds"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minutes"
    return f"{minutes // 60} hours"


def _send_status(cfg, chat_id, language, event, **kwargs) -> None:
    try:
        status_notifier.send(cfg, chat_id, language, event, **kwargs)
    except Exception as exc:
        logger.warning("Status notification failed for chat %s: %s", chat_id, exc)


def _process_listings(cfg, search: dict, listings: list[dict], chat_seeded: bool) -> None:
    chat_id = search["chat_id"]
    language = search["language"]

    for listing in listings:
        url = listing["url"]
        if not db.is_new_for_search(cfg.DB_PATH, chat_id, url):
            continue

        # Seed existing listings on the first successful poll for this chat.
        # NOTIFY_ON_FIRST_RUN opts into alerts for that initial result set.
        should_notify = chat_seeded or cfg.NOTIFY_ON_FIRST_RUN
        notification_ok = True

        if should_notify:
            try:
                notifier.send(cfg, listing, chat_id=chat_id, language=language)
            except Exception as exc:
                notification_ok = False
                logger.warning(
                    "Telegram notification failed for chat %s listing %s: %s",
                    chat_id,
                    url,
                    exc,
                    exc_info=True,
                )

        # A failed notification remains unseen and will be retried on the next poll.
        if notification_ok:
            db.mark_search_seen(cfg.DB_PATH, chat_id, url)
            if db.is_new(cfg.DB_PATH, url):
                db.mark_seen(cfg.DB_PATH, listing)


def monitor(cfg):
    states = {}

    while True:
        now = time.monotonic()
        searches = [
            s
            for s in db.get_active_searches(cfg.DB_PATH)
            if s.get("language") in ("nl", "en") and cfg.is_chat_allowed(s["chat_id"])
        ]
        if not searches:
            time.sleep(cfg.POLL_INTERVAL_SECONDS)
            continue

        active_ids = set()
        next_wakeup = now + cfg.POLL_INTERVAL_SECONDS

        for search in searches:
            chat_id = search["chat_id"]
            language = search["language"]
            active_ids.add(chat_id)
            state = states.setdefault(chat_id, SearchState())

            if state.next_run == 0.0:
                state.next_run = now
            if now < state.next_run:
                next_wakeup = min(next_wakeup, state.next_run)
                continue

            try:
                known_urls = db.get_seen_urls_for_search(cfg.DB_PATH, chat_id)
                listings = funda.search(search, cfg.MAX_SEARCH_PAGES, skip_urls=known_urls)
                recovered = state.was_failing
                state.schedule_success(time.monotonic(), cfg.POLL_INTERVAL_SECONDS)
                state.was_failing = False
                runtime_status.mark_success(chat_id, _next_run_wall(cfg.POLL_INTERVAL_SECONDS), len(listings))
                logger.info("Chat %s: Funda search succeeded (%d new listings)", chat_id, len(listings))

                if recovered:
                    _send_status(cfg, chat_id, language, "recovered", result_count=len(listings))

                chat_seeded = db.is_search_seeded(cfg.DB_PATH, chat_id)
                _process_listings(cfg, search, listings, chat_seeded)

            except Exception as exc:
                delay = state.schedule_failure(time.monotonic(), cfg.FUNDA_BACKOFF_BASE_SECONDS, cfg.FUNDA_BACKOFF_MAX_SECONDS)
                state.was_failing = True
                runtime_status.mark_failure(chat_id, _next_run_wall(delay), exc, state.failures)
                logger.warning(
                    "Funda search failed for chat %s (%s). Retrying in %s seconds (failure #%s)",
                    chat_id, exc, delay, state.failures, exc_info=True,
                )
                _send_status(
                    cfg,
                    chat_id,
                    language,
                    "search_error",
                    error=str(exc)[:500],
                    delay=_format_delay(delay),
                )

            next_wakeup = min(next_wakeup, state.next_run)

        for chat_id in list(states):
            if chat_id not in active_ids:
                del states[chat_id]

        sleep_for = max(1.0, next_wakeup - time.monotonic())
        time.sleep(min(sleep_for, cfg.POLL_INTERVAL_SECONDS))


def main():
    cfg = Config.from_env()
    db.init(cfg.DB_PATH)
    app = build_application(cfg)
    register_test_handler(app)
    logger.info("Telegram /test and /diagnose commands enabled")

    if cfg.TEST_MODE:
        logger.info("Telegram test mode enabled: live Funda polling is disabled; /test uses synthetic data")
        for search in db.get_active_searches(cfg.DB_PATH):
            if search.get("language") in ("nl", "en"):
                _send_status(cfg, search["chat_id"], search["language"], "test_mode")
    else:
        threading.Thread(target=monitor, args=(cfg,), daemon=True, name="funda-monitor").start()
        logger.info("Funda monitor started")
        for search in db.get_active_searches(cfg.DB_PATH):
            if search.get("language") in ("nl", "en"):
                _send_status(cfg, search["chat_id"], search["language"], "startup")

    logger.info("Starting Telegram bot")
    app.run_polling()


if __name__ == "__main__":
    main()
