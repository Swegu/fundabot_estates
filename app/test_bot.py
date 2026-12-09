import asyncio
import re
from html import unescape

import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as curl_requests
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CommandHandler, ContextTypes

from app import db, funda, notifier, test_data

_LANGUAGE = {"nl", "en"}
MAX_TEST_MESSAGES = 5
MESSAGE_DELAY_SECONDS = 0.3


def _language(search: dict) -> str:
    return search.get("language") if search.get("language") in _LANGUAGE else "en"


def _format_listing(listing: dict, language: str) -> str:
    return notifier.format_listing(listing, language=language, include_header=False)


def _listing_keyboard(url: str, language: str) -> InlineKeyboardMarkup:
    label = notifier.OPEN_BUTTON.get(language, notifier.OPEN_BUTTON["en"])
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, url=url)]])


def _response_summary(response, transport: str) -> list[str]:
    body = response.text or ""
    sample = body[:200_000].lower()
    soup = BeautifulSoup(body, "html.parser")
    title = " ".join(soup.title.stripped_strings) if soup.title else ""
    indicators = []
    for indicator in (
        "access denied",
        "captcha",
        "bm_sc",
        "bm-verify",
        "verify you are human",
        "akamai",
        "bot challenge",
    ):
        if indicator in sample:
            indicators.append(indicator)

    detail = [
        f"{transport}: HTTP {response.status_code}",
        f"Final URL: {response.url}",
        f"Content-Type: {response.headers.get('Content-Type', 'unknown')}",
        f"Body length: {len(body):,} bytes",
        f"Title: {title[:150] or '(none)'}",
        f"Blocked/challenge indicators: {', '.join(indicators) if indicators else 'none detected'}",
        f"Funda result markers: {'yes' if ('result-list-metadata' in sample or '/detail/koop/' in sample) else 'no'}",
    ]
    # A tiny, sanitized body preview makes it possible to recognize an HTML
    # challenge page without sending cookies, headers, or the complete page.
    preview = re.sub(r"\s+", " ", unescape(body[:500])).strip()
    detail.append(f"Body preview: {preview[:350] or '(empty)'}")
    return detail


def _diagnose_funda(url: str) -> str:
    lines = [f"URL tested: {url}"]
    headers = getattr(funda, "_HEADERS", {})

    try:
        with requests.Session() as session:
            session.headers.update(headers)
            response = session.get(url, timeout=30, allow_redirects=True)
            lines.extend(_response_summary(response, "requests"))
    except Exception as exc:
        lines.append(f"requests: transport error: {type(exc).__name__}: {exc}")

    try:
        with curl_requests.Session(impersonate=funda.IMPERSONATE) as session:
            session.headers.update(headers)
            response = session.get(
                url,
                timeout=30,
                allow_redirects=True,
            )
            lines.extend(_response_summary(response, "curl_cffi"))
    except Exception as exc:
        lines.append(f"curl_cffi: transport error: {type(exc).__name__}: {exc}")

    return "\n".join(lines)


async def _send_listings_capped(update: Update, listings: list[dict], language: str) -> None:
    shown = listings[:MAX_TEST_MESSAGES]
    for index, listing in enumerate(shown):
        await update.message.reply_text(
            _format_listing(listing, language),
            disable_web_page_preview=False,
            reply_markup=_listing_keyboard(listing["url"], language),
        )
        if index + 1 < len(shown):
            await asyncio.sleep(MESSAGE_DELAY_SECONDS)

    remaining = len(listings) - len(shown)
    if remaining > 0:
        if language == "nl":
            await update.message.reply_text(f"… en nog {remaining} woningen niet getoond (limiet: {MAX_TEST_MESSAGES}).")
        else:
            await update.message.reply_text(f"… and {remaining} more listings omitted (limit: {MAX_TEST_MESSAGES}).")


async def _run_synthetic_test(update: Update, cfg, chat_id: str, search: dict, language: str) -> None:
    search_id = search.get("id")
    matched = [
        test_data.listing_for_notification(item)
        for item in test_data.TEST_LISTINGS
        if test_data.matches_search(item, search)
    ]
    new_listings = []
    skipped = 0
    for listing in matched:
        if db.is_new_for_search(cfg.DB_PATH, chat_id, listing["url"], search_id=search_id):
            db.mark_search_seen(cfg.DB_PATH, chat_id, listing["url"], search_id=search_id)
            db.upsert_listing(cfg.DB_PATH, listing)
            new_listings.append(listing)
        else:
            skipped += 1

    if language == "nl":
        header = (
            f"🧪 Synthetische testmodus\n\n"
            f"{len(matched)} testwoningen matchen je filters "
            f"({len(new_listings)} nieuw, {skipped} al eerder gezien)."
        )
    else:
        header = (
            f"🧪 Synthetic test mode\n\n"
            f"{len(matched)} synthetic listings matched your filters "
            f"({len(new_listings)} new, {skipped} already seen)."
        )
    await update.message.reply_text(header)
    await _send_listings_capped(update, new_listings, language)


async def diagnose_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cfg = context.bot_data["cfg"]
    chat_id = str(update.effective_chat.id)
    search = db.get_search(cfg.DB_PATH, chat_id)
    if not search or search.get("language") not in _LANGUAGE:
        await update.message.reply_text("Please choose a language first / Kies eerst een taal.")
        return

    language = _language(search)
    try:
        url = funda.build_funda_link(search)
    except Exception as exc:
        if language == "nl":
            await update.message.reply_text(f"❌ Funda-diagnose mislukt:\n{exc}")
        else:
            await update.message.reply_text(f"❌ Funda diagnostic failed:\n{exc}")
        return

    diagnostics = await asyncio.to_thread(_diagnose_funda, url)
    if language == "nl":
        await update.message.reply_text("🩺 Funda response-diagnose\n\n" + diagnostics)
    else:
        await update.message.reply_text("🩺 Funda response diagnostic\n\n" + diagnostics)


async def test_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cfg = context.bot_data["cfg"]
    chat_id = str(update.effective_chat.id)
    search = db.get_search(cfg.DB_PATH, chat_id)
    if not search or search.get("language") not in _LANGUAGE:
        await update.message.reply_text("Please choose a language first / Kies eerst een taal.")
        return

    language = _language(search)
    if cfg.TEST_MODE:
        await _run_synthetic_test(update, cfg, chat_id, search, language)
        return

    try:
        listings = await asyncio.to_thread(
            funda.search,
            search,
            cfg.MAX_SEARCH_PAGES,
        )
    except Exception as exc:
        if language == "nl":
            await update.message.reply_text(f"❌ Funda-test mislukt:\n{exc}")
        else:
            await update.message.reply_text(f"❌ Funda test failed:\n{exc}")
        return

    if language == "nl":
        header = f"🧪 Funda-test\n\n{len(listings)} woningen gevonden met je huidige filters."
    else:
        header = f"🧪 Funda test\n\n{len(listings)} listings found with your current filters."

    await update.message.reply_text(header)
    await _send_listings_capped(update, listings, language)


def register(app) -> None:
    app.add_handler(CommandHandler("test", test_command))
    app.add_handler(CommandHandler("diagnose", diagnose_command))
