import logging

import requests

logger = logging.getLogger("notifier")


def send(cfg, listing: dict, chat_id=None) -> None:
    sqm = f"{listing['sqm']} m²" if listing["sqm"] != -1 else "m² unknown"
    text = (
        f"🏠 New Funda listing\n"
        f"{listing['address']}, {listing['city']}\n"
        f"€{listing['price']:,} — {sqm}\n"
        f"{listing['url']}"
    ).replace(",", ".")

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
