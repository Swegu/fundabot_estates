import logging

import requests

logger = logging.getLogger("notifier")


def send(cfg, listing: dict) -> None:
    sqm = f"{listing['sqm']} m²" if listing["sqm"] != -1 else "m² unknown"
    text = (
        f"🏠 New listing: {listing['address']}, {listing['city']}\n"
        f"€{listing['price']:,} — {sqm}\n"
        f"{listing['url']}"
    ).replace(",", ".")  # NL-style thousands separator

    resp = requests.post(
        f"https://api.telegram.org/bot{cfg.TELEGRAM_BOT_TOKEN}/sendMessage",
        json={
            "chat_id": cfg.TELEGRAM_CHAT_ID,
            "text": text,
            "disable_web_page_preview": False,
        },
        timeout=15,
    )
    if not resp.ok:
        logger.error("Telegram send failed (%s): %s", resp.status_code, resp.text)
