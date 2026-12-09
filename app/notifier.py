from __future__ import annotations

import logging
from urllib.parse import quote_plus

import requests

from app import db

logger = logging.getLogger("notifier")

HEADERS = {
    "en": "🏠 New Funda listing",
    "nl": "🏠 Nieuwe Funda woning",
}

PRICE_DROP_HEADERS = {
    "en": "📉 Price drop!",
    "nl": "📉 Prijsdaling!",
}

BACK_ON_MARKET_HEADERS = {
    "en": "🔄 Back on market!",
    "nl": "🔄 Weer beschikbaar!",
}

OPEN_BUTTON = {
    "en": "🔗 Funda",
    "nl": "🔗 Funda",
}

WATCH_BUTTON = {
    "en": "⭐ Watch",
    "nl": "⭐ Volgen",
}

WATCHING_BUTTON = {
    "en": "★ Watching",
    "nl": "★ Gevolgd",
}

MUTE_BUTTON = {
    "en": "👎 Mute",
    "nl": "👎 Dempen",
}

MAP_BUTTON = {
    "en": "🗺 Map",
    "nl": "🗺 Kaart",
}


def _fmt_eur(amount: int) -> str:
    return f"€{amount:,}".replace(",", ".")


def maps_url(listing: dict) -> str:
    if listing.get("lat") is not None and listing.get("lon") is not None:
        return f"https://www.google.com/maps/search/?api=1&query={listing['lat']},{listing['lon']}"
    query = quote_plus(f"{listing.get('address', '')}, {listing.get('postcode', '')} {listing.get('city', '')}".strip())
    return f"https://www.google.com/maps/search/?api=1&query={query}"


def format_listing(
    listing: dict,
    language: str = "en",
    *,
    include_header: bool = True,
    search_name: str | None = None,
    event_type: str = "new_listing",
    previous_price: int | None = None,
) -> str:
    language = language if language in HEADERS else "en"
    sqm_val = listing.get("sqm", -1)
    price_val = int(listing.get("price") or 0)

    price_line = f"💰 {_fmt_eur(price_val)}"
    if previous_price and previous_price > 0 and price_val > 0 and previous_price != price_val:
        delta = price_val - previous_price
        pct = (delta / previous_price) * 100
        sign = "+" if delta > 0 else ""
        price_line = f"💰 {_fmt_eur(previous_price)} → {_fmt_eur(price_val)} ({sign}{_fmt_eur(delta)} / {sign}{pct:.1f}%)"
    elif sqm_val and sqm_val > 0 and price_val > 0:
        per_sqm = round(price_val / sqm_val)
        price_line += f" ({_fmt_eur(per_sqm)}/m²)"

    details: list[str] = []
    if sqm_val and sqm_val > 0:
        details.append(f"📐 {sqm_val} m²")
    else:
        details.append("📐 m² onbekend" if language == "nl" else "📐 m² unknown")

    rooms = listing.get("rooms")
    bedrooms = listing.get("bedrooms")
    if rooms:
        room_word = "kamers" if language == "nl" else "rooms"
        if bedrooms:
            bed_word = "slpk" if language == "nl" else "bed"
            details.append(f"🚪 {rooms} {room_word} ({bedrooms} {bed_word})")
        else:
            details.append(f"🚪 {rooms} {room_word}")

    if listing.get("energy_label"):
        details.append(f"⚡ {listing['energy_label']}")
    if listing.get("year"):
        details.append(f"🏗 {listing['year']}")

    lines: list[str] = []
    if include_header:
        if event_type == "price_drop":
            header = PRICE_DROP_HEADERS[language]
        elif event_type == "back_on_market":
            header = BACK_ON_MARKET_HEADERS[language]
        else:
            header = HEADERS[language]
        if search_name and search_name != "Default":
            header = f"{header} [{search_name}]"
        lines.append(header)

    location = f"{listing['address']}, {listing['city']}"
    if listing.get("neighborhood"):
        location += f" ({listing['neighborhood']})"
    lines.append(f"📍 {location}")
    lines.append(price_line)
    lines.append(" | ".join(details))
    lines.append(listing["url"])
    return "\n".join(lines)


def build_action_markup_dict(
    listing: dict,
    language: str = "en",
    *,
    watched: bool = False,
) -> dict:
    language = language if language in HEADERS else "en"
    h = listing.get("url_hash") or db.url_hash(listing["url"])
    watch_text = WATCHING_BUTTON[language] if watched else WATCH_BUTTON[language]
    watch_cb = f"unwatch:{h}" if watched else f"watch:{h}"
    return {
        "inline_keyboard": [
            [
                {"text": OPEN_BUTTON[language], "url": listing["url"]},
                {"text": MAP_BUTTON[language], "url": maps_url(listing)},
            ],
            [
                {"text": watch_text, "callback_data": watch_cb},
                {"text": MUTE_BUTTON[language], "callback_data": f"mute:{h}"},
            ],
        ]
    }


def send(
    cfg,
    listing: dict,
    chat_id=None,
    language: str = "en",
    *,
    search_name: str | None = None,
    event_type: str = "new_listing",
    previous_price: int | None = None,
    watched: bool = False,
) -> None:
    language = language if language in HEADERS else "en"
    text = format_listing(
        listing,
        language=language,
        include_header=True,
        search_name=search_name,
        event_type=event_type,
        previous_price=previous_price,
    )
    markup = build_action_markup_dict(listing, language=language, watched=watched)

    target = chat_id or getattr(cfg, "TELEGRAM_CHAT_ID", None)
    if not target:
        raise RuntimeError("No Telegram chat ID configured")

    photo_url = (listing.get("photo_url") or "").strip()
    if photo_url and len(text) <= 1024:
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{cfg.TELEGRAM_BOT_TOKEN}/sendPhoto",
                json={
                    "chat_id": target,
                    "photo": photo_url,
                    "caption": text,
                    "reply_markup": markup,
                },
                timeout=15,
            )
            if resp.ok and resp.json().get("ok"):
                return
        except Exception as exc:
            logger.debug("sendPhoto failed for %s, falling back to sendMessage: %s", listing["url"], exc)

    response = requests.post(
        f"https://api.telegram.org/bot{cfg.TELEGRAM_BOT_TOKEN}/sendMessage",
        json={
            "chat_id": target,
            "text": text,
            "disable_web_page_preview": False,
            "reply_markup": markup,
        },
        timeout=15,
    )
    if not response.ok:
        response.raise_for_status()

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Telegram returned invalid JSON") from exc

    if not payload.get("ok"):
        raise RuntimeError(f"Telegram rejected message: {payload.get('description', 'unknown error')}")


async def send_async(
    bot,
    chat_id: str | int,
    listing: dict,
    language: str = "en",
    *,
    search_name: str | None = None,
    event_type: str = "new_listing",
    previous_price: int | None = None,
    watched: bool = False,
) -> None:
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup

    language = language if language in HEADERS else "en"
    text = format_listing(
        listing,
        language=language,
        include_header=True,
        search_name=search_name,
        event_type=event_type,
        previous_price=previous_price,
    )
    markup_dict = build_action_markup_dict(listing, language=language, watched=watched)
    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    btn["text"],
                    url=btn.get("url"),
                    callback_data=btn.get("callback_data"),
                )
                for btn in row
            ]
            for row in markup_dict["inline_keyboard"]
        ]
    )

    photo_url = (listing.get("photo_url") or "").strip()
    if photo_url and len(text) <= 1024:
        try:
            await bot.send_photo(chat_id=chat_id, photo=photo_url, caption=text, reply_markup=keyboard)
            return
        except Exception as exc:
            logger.debug("Async send_photo failed for %s, falling back to send_message: %s", listing["url"], exc)

    await bot.send_message(
        chat_id=chat_id,
        text=text,
        disable_web_page_preview=False,
        reply_markup=keyboard,
    )
