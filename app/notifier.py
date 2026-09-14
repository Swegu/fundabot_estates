import logging

import requests

logger = logging.getLogger("notifier")


MESSAGES = {
    "en": "🏠 New Funda listing\n{address}, {city}\n€{price} — {sqm}\n{url}",
    "nl": "🏠 Nieuwe Funda woning\n{address}, {city}\n€{price} — {sqm}\n{url}",
}


def send(cfg, listing: dict, chat_id=None, language="en") -> None:
    language = language if language in MESSAGES else "en"
    sqm = f"{listing['sqm']} m²" if listing["sqm"] != -1 else ("m² onbekend" if language == "nl" else "m² unknown")
    text = MESSAGES[language].format(
        address=listing["address"],
        city=listing["city"],
        price=f"{listing['price']:,}".replace(",", "."),
        sqm=sqm,
        url=listing["url"],
    )

    target = chat_id or getattr(cfg, "TELEGRAM_CHAT_ID", None)
    if not target:
        logger.warning("No Telegram chat ID configured; skipping notification")
        return

    resp = requests.post(
        f"https://api.telegram.org/bot{cfg.TELEGRAM_BOT_TOKEN}/sendMessage",
        json={"chat_id": target, "text": text, "disable_web_page_preview": False},
        timeout=15,
    )
    if not resp.ok:
        logger.error("Telegram send failed (%s): %s", resp.status_code, resp.text)
