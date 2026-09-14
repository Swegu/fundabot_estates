import asyncio

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

from app import funda
from app import db
from app.config import Config


def _language(search):
    return search.get("language") if search.get("language") in ("nl", "en") else "en"


def _format_listing(listing, language):
    sqm = f"{listing['sqm']} m²" if listing["sqm"] != -1 else ("m² onbekend" if language == "nl" else "m² unknown")
    price = f"€{listing['price']:,}".replace(",", ".")
    return (
        f"🏠 {listing['address']}, {listing['city']}\n"
        f"💰 {price} | 📐 {sqm}\n"
        f"🔗 {listing['url']}"
    )


async def test_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    search = db.get_search(Config.DB_PATH, chat_id)
    if not search or search.get("language") not in ("nl", "en"):
        await update.message.reply_text("Please choose a language first / Kies eerst een taal.")
        return

    language = _language(search)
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
