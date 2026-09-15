import json
import logging
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from app import db, funda, notifier, runtime_status, status_notifier
import app.bot as bot_module
from app.bot import build_application
from app.config import Config
from app.test_bot import register as register_test_handler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("runner")


def _funda_city_slug(value: str) -> str:
    """Convert a user-entered city name into Funda's URL slug form."""
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = value.encode("ascii", "ignore").decode("ascii").lower().strip()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def _range_value(minimum, maximum) -> str | None:
    if not minimum and not maximum:
        return None
    low = str(minimum) if minimum else ""
    high = str(maximum) if maximum else ""
    return f"{low}-{high}"


def _funda_json_array(values) -> str:
    return json.dumps(list(values), separators=(",", ":"))


def _fixed_funda_link(search: dict) -> str:
    """Build the Funda URL using the current website query format."""
    params: list[tuple[str, str]] = []
    cities = [_funda_city_slug(city) for city in (search.get("cities") or []) if str(city).strip()]
    radius_km = int(search.get("radius_km") or 0)

    if cities:
        if radius_km and len(cities) != 1:
            raise ValueError("Funda radius search requires exactly one location")
        params.append(("selected_area", "+".join(cities)))
        if radius_km:
            params.append(("radius_search", str(radius_km)))

    for key, minimum_key, maximum_key in (
        ("price", "min_price", "max_price"),
        ("floor_area", "min_sqm", "max_sqm"),
        ("rooms", "min_rooms", "max_rooms"),
        ("bedrooms", "min_bedrooms", "max_bedrooms"),
    ):
        value = _range_value(search.get(minimum_key), search.get(maximum_key))
        if value:
            params.append((key, value))

    object_types = [str(value).strip().lower() for value in (search.get("object_types") or []) if str(value).strip()]
    if object_types:
        params.append(("object_type", object_types[0] if len(object_types) == 1 else _funda_json_array(object_types)))

    energy_labels = [str(value).strip().upper() for value in (search.get("energy_labels") or []) if str(value).strip()]
    if energy_labels:
        params.append(("energy_label", energy_labels[0] if len(energy_labels) == 1 else _funda_json_array(energy_labels)))

    construction_period = search.get("construction_period")
    if construction_period:
        params.append(("construction_period", str(construction_period)))
    else:
        construction_periods = (
            ("before_1906", 0, 1905), ("1906_to_1930", 1906, 1930), ("1931_to_1944", 1931, 1944),
            ("1945_to_1959", 1945, 1959), ("1960_to_1970", 1960, 1970), ("1971_to_1980", 1971, 1980),
            ("1981_to_1990", 1981, 1990), ("1991_to_2000", 1991, 2000), ("2001_to_2010", 2001, 2010),
            ("2011_to_2020", 2011, 2020), ("after_2020", 2021, 9999),
        )
        minimum = int(search.get("min_year") or 0)
        maximum = int(search.get("max_year") or 0)
        for period, period_min, period_max in construction_periods:
            if minimum == period_min and (maximum == period_max or (period == "after_2020" and maximum == 0)):
                params.append(("construction_period", period))
                break

    publication_days = int(search.get("publication_days") or 0)
    if publication_days:
        params.append(("publication_date", str(publication_days)))

    query = urlencode(params)
    return "https://www.funda.nl/zoeken/koop" + (f"?{query}" if query else "")


# Use the same corrected builder for live monitoring and the Telegram /link command.
funda.build_funda_link = _fixed_funda_link
bot_module.build_funda_link = _fixed_funda_link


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
    return datetime.now(timezone.utc) + timedelta(seconds=seconds)


def _format_delay(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} seconds"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minutes"
    return f"{minutes // 60} hours"


def monitor(cfg):
    first_run = not db.is_seeded(cfg.DB_PATH)
    states = {}

    while True:
        now = time.monotonic()
        searches = [s for s in db.get_active_searches(cfg.DB_PATH) if s.get("language") in ("nl", "en")]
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
                listings = funda.search(search, cfg.MAX_SEARCH_PAGES)
                recovered = state.was_failing
                state.schedule_success(time.monotonic(), cfg.POLL_INTERVAL_SECONDS)
                state.was_failing = False
                runtime_status.mark_success(chat_id, _next_run_wall(cfg.POLL_INTERVAL_SECONDS), len(listings))
                logger.info("Chat %s: Funda search succeeded (%d results)", chat_id, len(listings))

                if recovered:
                    status_notifier.send(cfg, chat_id, language, "recovered", result_count=len(listings))

                for listing in listings:
                    if not db.is_new_for_search(cfg.DB_PATH, chat_id, listing["url"]):
                        continue

                    should_notify = not first_run or cfg.NOTIFY_ON_FIRST_RUN
                    if should_notify:
                        notifier.send(cfg, listing, chat_id=chat_id, language=language)

                    db.mark_search_seen(cfg.DB_PATH, chat_id, listing["url"])
                    if db.is_new(cfg.DB_PATH, listing["url"]):
                        db.mark_seen(cfg.DB_PATH, listing)

            except Exception as exc:
                delay = state.schedule_failure(time.monotonic(), cfg.FUNDA_BACKOFF_BASE_SECONDS, cfg.FUNDA_BACKOFF_MAX_SECONDS)
                state.was_failing = True
                runtime_status.mark_failure(chat_id, _next_run_wall(delay), exc, state.failures)
                logger.warning(
                    "Funda search failed for chat %s (%s). Retrying in %s seconds (failure #%s)",
                    chat_id, exc, delay, state.failures, exc_info=True,
                )
                status_notifier.send(cfg, chat_id, language, "search_error", error=str(exc)[:500], delay=_format_delay(delay))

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
    register_test_handler(app)
    logger.info("Telegram /test command enabled")

    if cfg.TEST_MODE:
        logger.info("Telegram test mode enabled: live Funda polling is disabled; /test is available")
        for search in db.get_active_searches(cfg.DB_PATH):
            if search.get("language") in ("nl", "en"):
                status_notifier.send(cfg, search["chat_id"], search["language"], "test_mode")
    else:
        threading.Thread(target=monitor, args=(cfg,), daemon=True, name="funda-monitor").start()
        logger.info("Funda monitor started")
        for search in db.get_active_searches(cfg.DB_PATH):
            if search.get("language") in ("nl", "en"):
                status_notifier.send(cfg, search["chat_id"], search["language"], "startup")

    logger.info("Starting Telegram bot")
    app.run_polling()


if __name__ == "__main__":
    main()
