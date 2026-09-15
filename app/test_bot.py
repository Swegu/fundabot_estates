import asyncio
import re
from html import unescape
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as curl_requests

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

from app import funda
from app import db
from app.config import Config


_LANGUAGE = {"nl", "en"}


def _language(search):
    return search.get("language") if search.get("language") in _LANGUAGE else "en"


def _format_listing(listing, language):
    sqm = f"{listing['sqm']} m²" if listing["sqm"] != -1 else ("m² onbekend" if language == "nl" else "m² unknown")
    price = f"€{listing['price']:,}".replace(",", ".")
    return (
        f"🏠 {listing['address']}, {listing['city']}\n"
        f"💰 {price} | 📐 {sqm}\n"
        f"🔗 {listing['url']}"
    )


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
        with curl_requests.Session(impersonate="chrome124") as session:
            session.headers.update(headers)
            response = session.get(
                url,
                timeout=30,
                allow_redirects=True,
                http_version="v1",
            )
            lines.extend(_response_summary(response, "curl_cffi"))
    except Exception as exc:
        lines.append(f"curl_cffi: transport error: {type(exc).__name__}: {exc}")

    return "\n".join(lines)


async def test_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    search = db.get_search(Config.DB_PATH, chat_id)
    if not search or search.get("language") not in _LANGUAGE:
        await update.message.reply_text("Please choose a language first / Kies eerst een taal.")
        return

    language = _language(search)
    try:
        url = funda.build_funda_link(search)
    except Exception as exc:
        if language == "nl":
            await update.message.reply_text(f"❌ Funda-test mislukt:\n{exc}")
        else:
            await update.message.reply_text(f"❌ Funda test failed:\n{exc}")
        return

    diagnostics = await asyncio.to_thread(_diagnose_funda, url)
    if language == "nl":
        await update.message.reply_text("🧪 Funda response-diagnose\n\n" + diagnostics)
    else:
        await update.message.reply_text("🧪 Funda response diagnostic\n\n" + diagnostics)

    try:
        listings = await asyncio.to_thread(
            funda.search,
            search,
            Config().MAX_SEARCH_PAGES,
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

    for listing in listings:
        await update.message.reply_text(_format_listing(listing, language), disable_web_page_preview=False)


def register(app) -> None:
    app.add_handler(CommandHandler("test", test_command))
