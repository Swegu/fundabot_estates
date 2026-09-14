from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

from app import db, notifier
from app.config import Config
from app.test_data import TEST_LISTINGS, listing_for_notification, matches_search


def _language(search):
    return search.get("language") if search.get("language") in ("nl", "en") else "en"


async def test_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    search = db.get_search(Config.DB_PATH, chat_id)
    if not search or search.get("language") not in ("nl", "en"):
        await update.message.reply_text("Please choose a language first / Kies eerst een taal.")
        return

    language = _language(search)
    matched = [item for item in TEST_LISTINGS if matches_search(item, search)]
    new_items = []
    already_seen = []

    for item in matched:
        listing = listing_for_notification(item)
        if not db.is_new_for_search(Config.DB_PATH, chat_id, listing["url"]):
            already_seen.append(item["id"])
            continue
        new_items.append(item["id"])
        db.mark_search_seen(Config.DB_PATH, chat_id, listing["url"])
        if db.is_new(Config.DB_PATH, listing["url"]):
            db.mark_seen(Config.DB_PATH, listing)
        notifier.send(cfg=Config(), listing=listing, chat_id=chat_id, language=language)

    unmatched = [item["id"] for item in TEST_LISTINGS if not matches_search(item, search)]

    if language == "nl":
        text = (
            "🧪 Test voltooid\n\n"
            f"Matches: {', '.join(new_items) if new_items else 'geen nieuwe'}\n"
            f"Al gezien: {', '.join(already_seen) if already_seen else 'geen'}\n"
            f"Gefilterd: {', '.join(unmatched) if unmatched else 'geen'}\n\n"
            "Voer /test opnieuw uit om de duplicate-beveiliging te testen."
        )
    else:
        text = (
            "🧪 Test completed\n\n"
            f"Matches: {', '.join(new_items) if new_items else 'none new'}\n"
            f"Already seen: {', '.join(already_seen) if already_seen else 'none'}\n"
            f"Filtered out: {', '.join(unmatched) if unmatched else 'none'}\n\n"
            "Run /test again to test duplicate protection."
        )

    await update.message.reply_text(text)


def register(app) -> None:
    app.add_handler(CommandHandler("test", test_command))
