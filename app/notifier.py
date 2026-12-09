import logging

import requests

logger = logging.getLogger("notifier")


HEADERS = {
    "en": "🏠 New Funda listing",
    "nl": "🏠 Nieuwe Funda woning",
}

OPEN_BUTTON = {
    "en": "🔗 View on Funda",
    "nl": "🔗 Bekijk op Funda",
}


def _fmt_eur(amount: int) -> str:
    return f"€{amount:,}".replace(",", ".")


def format_listing(listing: dict, language: str = "en", *, include_header: bool = True) -> str:
    language = language if language in HEADERS else "en"
    sqm_val = listing.get("sqm", -1)
    price_val = int(listing.get("price") or 0)

    price_line = f"💰 {_fmt_eur(price_val)}"
    if sqm_val and sqm_val > 0 and price_val > 0:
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
        lines.append(HEADERS[language])
    lines.append(f"📍 {listing['address']}, {listing['city']}")
    lines.append(price_line)
    lines.append(" | ".join(details))
    lines.append(listing["url"])
    return "\n".join(lines)


def send(cfg, listing: dict, chat_id=None, language="en") -> None:
    language = language if language in HEADERS else "en"
    text = format_listing(listing, language=language, include_header=True)

    target = chat_id or getattr(cfg, "TELEGRAM_CHAT_ID", None)
    if not target:
        raise RuntimeError("No Telegram chat ID configured")

    response = requests.post(
        f"https://api.telegram.org/bot{cfg.TELEGRAM_BOT_TOKEN}/sendMessage",
        json={
            "chat_id": target,
            "text": text,
            "disable_web_page_preview": False,
            "reply_markup": {
                "inline_keyboard": [[{"text": OPEN_BUTTON[language], "url": listing["url"]}]],
            },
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
