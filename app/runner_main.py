from __future__ import annotations

import asyncio
import logging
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


def _compute_backoff(failures: int, base_seconds: int, max_seconds: int) -> int:
    return min(base_seconds * (2 ** max(0, failures - 1)), max_seconds)


def _next_run_wall(seconds: int) -> datetime:
    return datetime.now(UTC) + timedelta(seconds=seconds)


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _format_delay(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} seconds"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minutes"
    return f"{minutes // 60} hours"


def _parse_hhmm(value: str) -> int | None:
    if not value or ":" not in value:
        return None
    try:
        hour, minute = value.strip().split(":", 1)
        h, m = int(hour), int(minute)
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h * 60 + m
    except ValueError:
        return None
    return None


def is_in_quiet_hours(chat: dict | None, now: datetime | None = None) -> bool:
    if not chat:
        return False
    start = _parse_hhmm(chat.get("quiet_start") or "")
    end = _parse_hhmm(chat.get("quiet_end") or "")
    if start is None or end is None or start == end:
        return False
    current = now or datetime.now(UTC)
    minute_of_day = current.hour * 60 + current.minute
    if start < end:
        return start <= minute_of_day < end
    # Overnight window, e.g. 22:30 -> 07:30
    return minute_of_day >= start or minute_of_day < end


def _is_digest_due(chat: dict | None, now: datetime | None = None) -> bool:
    if not chat:
        return True
    target = _parse_hhmm(chat.get("digest_time") or "08:00")
    if target is None:
        return True
    current = now or datetime.now(UTC)
    minute_of_day = current.hour * 60 + current.minute
    return minute_of_day >= target


def _send_status(cfg, chat_id, language, event, **kwargs) -> None:
    try:
        status_notifier.send(cfg, chat_id, language, event, **kwargs)
    except Exception as exc:
        logger.warning("Status notification failed for chat %s: %s", chat_id, exc)


def _process_listings(cfg, search: dict, listings: list[dict], chat_seeded: bool) -> None:
    """Synchronous listing processor (retained for compatibility and unit tests)."""
    chat_id = search["chat_id"]
    search_id = search.get("id")
    language = search["language"]
    search_name = search.get("name")

    for listing in listings:
        url = listing["url"]
        if not db.is_new_for_search(cfg.DB_PATH, chat_id, url, search_id=search_id):
            continue

        flags = db.get_user_listing_flags(cfg.DB_PATH, chat_id, url)
        should_notify = (chat_seeded or cfg.NOTIFY_ON_FIRST_RUN) and not flags["muted"]
        notification_ok = True

        if should_notify:
            try:
                notifier.send(
                    cfg,
                    listing,
                    chat_id=chat_id,
                    language=language,
                    search_name=search_name,
                    watched=flags["watched"],
                )
            except Exception as exc:
                notification_ok = False
                logger.warning(
                    "Telegram notification failed for chat %s listing %s: %s",
                    chat_id,
                    url,
                    exc,
                    exc_info=True,
                )

        if notification_ok:
            db.mark_search_seen(cfg.DB_PATH, chat_id, url, search_id=search_id)
            db.upsert_listing(cfg.DB_PATH, listing)


async def _deliver_or_queue(
    bot,
    cfg: Config,
    chat: dict | None,
    search: dict,
    listing: dict,
    *,
    event_type: str = "new_listing",
    previous_price: int | None = None,
) -> bool:
    chat_id = search["chat_id"]
    search_id = search["id"]
    language = search["language"]
    search_name = search.get("name")
    url = listing["url"]
    flags = db.get_user_listing_flags(cfg.DB_PATH, chat_id, url)
    if flags["muted"]:
        return True

    now = datetime.now(UTC)
    defer = search.get("delivery_mode") == "digest" or is_in_quiet_hours(chat, now)
    if defer:
        db.enqueue_notification(
            cfg.DB_PATH,
            chat_id,
            search_id,
            url,
            event_type,
            {
                "listing": listing,
                "search_name": search_name,
                "previous_price": previous_price,
                "language": language,
            },
        )
        return True

    try:
        await notifier.send_async(
            bot,
            chat_id,
            listing,
            language=language,
            search_name=search_name,
            event_type=event_type,
            previous_price=previous_price,
            watched=flags["watched"],
        )
        return True
    except Exception as exc:
        logger.warning("Async notification failed for chat %s listing %s: %s", chat_id, url, exc, exc_info=True)
        return False


async def _process_card_changes(bot, cfg: Config, chat: dict | None, search: dict, cards: dict[str, dict]) -> None:
    """Detect price drops or back-on-market changes on already-seen listings at 0 extra requests."""
    for card in cards.values():
        existing = db.get_listing(cfg.DB_PATH, card["url"])
        if not existing:
            continue
        change = db.upsert_listing(
            cfg.DB_PATH,
            {
                "url": existing["url"],
                "price": card.get("price") or existing["price"],
                "status": card.get("status") or existing["status"],
            },
        )
        updated = db.get_listing(cfg.DB_PATH, existing["url"]) or existing
        if change["price_changed"] and updated["price"] < (change["previous_price"] or 0):
            logger.info("Price drop detected for %s: %s -> %s", existing["url"], change["previous_price"], updated["price"])
            await _deliver_or_queue(
                bot,
                cfg,
                chat,
                search,
                updated,
                event_type="price_drop",
                previous_price=change["previous_price"],
            )
        elif change["status_changed"] and updated["status"] == "available" and change["previous_status"] != "available":
            logger.info("Back on market detected for %s", existing["url"])
            await _deliver_or_queue(bot, cfg, chat, search, updated, event_type="back_on_market")


async def poll_one_search(bot, cfg: Config, search: dict) -> list[dict]:
    """Poll a single search asynchronously, persist state, and deliver/queue notifications."""
    search_id = search["id"]
    chat_id = search["chat_id"]
    language = search["language"]
    chat = db.get_chat(cfg.DB_PATH, chat_id)
    state = db.get_search_state(cfg.DB_PATH, search_id)

    try:
        known_urls = db.get_seen_urls_for_search(cfg.DB_PATH, chat_id, search_id=search_id)
        listings, cards = await funda.search_async(search, cfg.MAX_SEARCH_PAGES, skip_urls=known_urls)
        recovered = state["was_failing"]
        now = datetime.now(UTC)
        next_run = now + timedelta(seconds=cfg.POLL_INTERVAL_SECONDS)

        db.save_search_state(
            cfg.DB_PATH,
            search_id,
            failures=0,
            next_run_at=next_run.isoformat(),
            last_success_at=now.isoformat(),
            last_error=None,
            last_result_count=len(listings),
            was_failing=False,
        )
        runtime_status.mark_success(chat_id, next_run, len(listings))
        logger.info("Search %s (%s) succeeded (%d new listings)", search_id, search.get("name"), len(listings))

        if recovered:
            await asyncio.to_thread(_send_status, cfg, chat_id, language, "recovered", result_count=len(listings))

        chat_seeded = db.is_search_seeded(cfg.DB_PATH, chat_id, search_id=search_id)
        for listing in listings:
            url = listing["url"]
            if not db.is_new_for_search(cfg.DB_PATH, chat_id, url, search_id=search_id):
                continue
            should_notify = chat_seeded or cfg.NOTIFY_ON_FIRST_RUN
            ok = True
            if should_notify:
                ok = await _deliver_or_queue(bot, cfg, chat, search, listing, event_type="new_listing")
            if ok:
                db.mark_search_seen(cfg.DB_PATH, chat_id, url, search_id=search_id)
                db.upsert_listing(cfg.DB_PATH, listing)

        if cards:
            await _process_card_changes(bot, cfg, chat, search, cards)

        return listings

    except Exception as exc:
        failures = state["failures"] + 1
        delay = _compute_backoff(failures, cfg.FUNDA_BACKOFF_BASE_SECONDS, cfg.FUNDA_BACKOFF_MAX_SECONDS)
        next_run = _next_run_wall(delay)
        db.save_search_state(
            cfg.DB_PATH,
            search_id,
            failures=failures,
            next_run_at=next_run.isoformat(),
            last_success_at=state["last_success_at"],
            last_error=str(exc)[:500],
            last_result_count=state["last_result_count"],
            was_failing=True,
        )
        runtime_status.mark_failure(chat_id, next_run, exc, failures)
        logger.warning(
            "Funda search %s failed for chat %s (%s). Retrying in %s seconds (failure #%s)",
            search_id,
            chat_id,
            exc,
            delay,
            failures,
            exc_info=True,
        )
        await asyncio.to_thread(
            _send_status,
            cfg,
            chat_id,
            language,
            "search_error",
            error=str(exc)[:500],
            delay=_format_delay(delay),
        )
        return []


async def poll_searches_job(context) -> None:
    cfg: Config = context.bot_data["cfg"]
    if cfg.TEST_MODE:
        return
    now = datetime.now(UTC)
    searches = [
        s
        for s in db.get_active_searches(cfg.DB_PATH)
        if s.get("language") in ("nl", "en") and cfg.is_chat_allowed(s["chat_id"])
    ]
    for search in searches:
        state = db.get_search_state(cfg.DB_PATH, search["id"])
        next_run = _parse_iso(state["next_run_at"])
        if next_run is not None and now < next_run:
            continue
        await poll_one_search(context.bot, cfg, search)


async def watch_favorites_job(context) -> None:
    """Re-fetch detail pages periodically ONLY for ⭐ watched favorites."""
    cfg: Config = context.bot_data["cfg"]
    if cfg.TEST_MODE:
        return
    watched = db.get_watched_listings(cfg.DB_PATH)
    if not watched:
        return

    by_url: dict[str, list[dict]] = {}
    for item in watched:
        if cfg.is_chat_allowed(item["chat_id"]):
            by_url.setdefault(item["url"], []).append(item)

    for url, watchers in by_url.items():
        try:
            fresh = await funda.fetch_detail_async(url)
        except Exception as exc:
            logger.warning("Favorite watch refresh failed for %s: %s", url, exc)
            continue

        change = db.upsert_listing(cfg.DB_PATH, fresh)
        updated = db.get_listing(cfg.DB_PATH, url) or fresh
        event_type = None
        if change["price_changed"] and updated["price"] < (change["previous_price"] or 0):
            event_type = "price_drop"
        elif change["status_changed"] and updated["status"] == "available" and change["previous_status"] != "available":
            event_type = "back_on_market"

        if not event_type:
            continue

        for w in watchers:
            chat = db.get_chat(cfg.DB_PATH, w["chat_id"])
            language = (chat or {}).get("language") or "en"
            try:
                await notifier.send_async(
                    context.bot,
                    w["chat_id"],
                    updated,
                    language=language,
                    event_type=event_type,
                    previous_price=change["previous_price"],
                    watched=True,
                )
            except Exception as exc:
                logger.warning("Favorite alert failed for chat %s url %s: %s", w["chat_id"], url, exc)


async def flush_pending_notifications_job(context) -> None:
    """Deliver queued quiet-hours / daily-digest notifications when due."""
    cfg: Config = context.bot_data["cfg"]
    pending = db.list_pending_notifications(cfg.DB_PATH)
    if not pending:
        return

    now = datetime.now(UTC)
    by_chat: dict[str, list[dict]] = {}
    for item in pending:
        by_chat.setdefault(item["chat_id"], []).append(item)

    for chat_id, items in by_chat.items():
        chat = db.get_chat(cfg.DB_PATH, chat_id)
        if is_in_quiet_hours(chat, now):
            continue
        if not _is_digest_due(chat, now):
            continue

        delivered_ids: list[int] = []
        for item in items:
            payload = item["payload"]
            listing = payload["listing"]
            flags = db.get_user_listing_flags(cfg.DB_PATH, chat_id, listing["url"])
            if flags["muted"]:
                delivered_ids.append(item["id"])
                continue
            try:
                await notifier.send_async(
                    context.bot,
                    chat_id,
                    listing,
                    language=payload.get("language") or "en",
                    search_name=payload.get("search_name"),
                    event_type=item["event_type"],
                    previous_price=payload.get("previous_price"),
                    watched=flags["watched"],
                )
                delivered_ids.append(item["id"])
                await asyncio.sleep(0.3)
            except Exception as exc:
                logger.warning("Failed flushing queued alert %s for chat %s: %s", item["id"], chat_id, exc)
        db.delete_pending_notifications(cfg.DB_PATH, delivered_ids)


async def _start_web_server_if_enabled(application) -> None:
    cfg: Config = application.bot_data["cfg"]
    if not cfg.WEB_PORT:
        return
    try:
        import uvicorn

        from app.web import create_web_app

        web_app = create_web_app(cfg, bot=application.bot)
        uv_cfg = uvicorn.Config(web_app, host=cfg.WEB_HOST, port=cfg.WEB_PORT, log_level="info")
        server = uvicorn.Server(uv_cfg)
        application.bot_data["web_server"] = server
        application.bot_data["web_task"] = asyncio.create_task(server.serve(), name="web-dashboard")
        logger.info("Embedded Web Dashboard listening on http://%s:%s", cfg.WEB_HOST, cfg.WEB_PORT)
    except Exception as exc:
        logger.error("Failed to start embedded Web Dashboard: %s", exc, exc_info=True)


async def _stop_web_server(application) -> None:
    server = application.bot_data.get("web_server")
    task = application.bot_data.get("web_task")
    if server is not None:
        server.should_exit = True
    if task is not None:
        try:
            await asyncio.wait_for(task, timeout=5)
        except Exception:
            task.cancel()


def main():
    cfg = Config.from_env()
    db.init(cfg.DB_PATH)
    app = build_application(cfg, extra_post_init=_start_web_server_if_enabled, post_shutdown=_stop_web_server)
    register_test_handler(app)
    logger.info("Telegram /test and /diagnose commands enabled")

    if app.job_queue is not None:
        if not cfg.TEST_MODE:
            app.job_queue.run_repeating(poll_searches_job, interval=30, first=5, name="funda-poll")
            app.job_queue.run_repeating(
                watch_favorites_job,
                interval=cfg.FAVORITES_CHECK_INTERVAL_SECONDS,
                first=120,
                name="favorites-watch",
            )
            logger.info("Async Funda JobQueue scheduler started")
        app.job_queue.run_repeating(flush_pending_notifications_job, interval=300, first=60, name="flush-pending")

    notified_chats: set[str] = set()
    event = "test_mode" if cfg.TEST_MODE else "startup"
    for search in db.get_active_searches(cfg.DB_PATH):
        cid = search["chat_id"]
        if cid not in notified_chats and search.get("language") in ("nl", "en") and cfg.is_chat_allowed(cid):
            notified_chats.add(cid)
            _send_status(cfg, cid, search["language"], event)

    logger.info("Starting Telegram bot")
    app.run_polling()


if __name__ == "__main__":
    main()
