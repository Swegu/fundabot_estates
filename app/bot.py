import asyncio
import logging
from urllib.parse import quote_plus

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from app import db
from app.config import Config

logger = logging.getLogger("bot")


def _search(chat_id: int) -> dict:
    return db.get_search(Config.DB_PATH, str(chat_id)) or {
        "chat_id": str(chat_id), "min_price": 0, "max_price": 0, "min_sqm": 0,
        "cities": [], "active": True,
    }


def _summary(s: dict) -> str:
    def money(v): return "geen limiet" if not v else f"€{v:,}".replace(",", ".")
    cities = ", ".join(s["cities"]) if s["cities"] else "alle locaties"
    return (
        "🔎 *Funda koopfilters*\n\n"
        f"📍 Locatie: {cities}\n"
        f"💰 Prijs: {money(s['min_price'])} – {money(s['max_price'])}\n"
        f"📐 Woonoppervlak: {s['min_sqm'] or 'geen minimum'} m²\n"
        f"▶️ Monitoring: {'aan' if s['active'] else 'uit'}"
    )


def _keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📍 Locatie", callback_data="set_city"),
         InlineKeyboardButton("💰 Prijs", callback_data="set_price")],
        [InlineKeyboardButton("📐 Oppervlak", callback_data="set_sqm")],
        [InlineKeyboardButton("▶️ Monitoring aan/uit", callback_data="toggle")],
        [InlineKeyboardButton("🔗 Funda zoeklink", callback_data="link")],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🏠 *Funda Koop Bot*\n\nGebruik /filters om je zoekopdracht in te stellen.\n"
        "/help toont alle commando's.", parse_mode="Markdown", reply_markup=_keyboard()
    )


async def filters(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(_summary(_search(update.effective_chat.id)), parse_mode="Markdown", reply_markup=_keyboard())


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await filters(update, context)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "*Commando's*\n\n/filters – toon filters\n"
        "/price MIN MAX – bijv. /price 300000 500000\n"
        "/sqm MIN – bijv. /sqm 80\n"
        "/city Rotterdam – locatie instellen\n"
        "/city – locatie wissen\n"
        "/on en /off – monitoring\n"
        "/link – maak een Funda zoeklink",
        parse_mode="Markdown",
    )


async def price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        values = [int(x) for x in context.args]
        if len(values) != 2 or values[0] < 0 or values[1] < 0 or (values[1] and values[0] > values[1]):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Gebruik: /price MIN MAX\nVoor geen minimum/maximum gebruik 0.")
        return
    s = _search(update.effective_chat.id)
    s.update(min_price=values[0], max_price=values[1])
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def sqm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        value = int(context.args[0]) if len(context.args) == 1 else -1
        if value < 0: raise ValueError
    except ValueError:
        await update.message.reply_text("Gebruik: /sqm MIN, bijvoorbeeld /sqm 80")
        return
    s = _search(update.effective_chat.id)
    s["min_sqm"] = value
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = _search(update.effective_chat.id)
    s["cities"] = [" ".join(context.args).strip().lower()] if context.args else []
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def on(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = _search(update.effective_chat.id); s["active"] = True
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def off(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = _search(update.effective_chat.id); s["active"] = False
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


def _funda_link(s: dict) -> str:
    # The exact internal Funda request remains configured separately. This link is a
    # convenient human-facing search URL; the monitor still uses FUNDA_QUERY_URL/POST_DATA.
    parts = []
    if s["cities"]:
        parts.append(f"selected_area=[{quote_plus(s['cities'][0])}]")
    if s["min_price"]: parts.append(f"price_min={s['min_price']}")
    if s["max_price"]: parts.append(f"price_max={s['max_price']}")
    if s["min_sqm"]: parts.append(f"floor_area_min={s['min_sqm']}")
    return "https://www.funda.nl/zoeken/koop/" + ("?" + "&".join(parts) if parts else "")


async def link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = _search(update.effective_chat.id)
    await update.message.reply_text(_funda_link(s), disable_web_page_preview=True)


async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    s = _search(query.message.chat.id)
    if query.data == "toggle":
        s["active"] = not s["active"]
        db.save_search(Config.DB_PATH, query.message.chat.id, s)
        await query.edit_message_text(_summary(s), parse_mode="Markdown", reply_markup=_keyboard())
    elif query.data == "link":
        await query.message.reply_text(_funda_link(s), disable_web_page_preview=True)
    elif query.data == "set_city":
        await query.message.reply_text("Gebruik /city Rotterdam (of /city om de locatie te wissen).")
    elif query.data == "set_price":
        await query.message.reply_text("Gebruik /price 300000 500000. Gebruik 0 voor geen limiet.")
    elif query.data == "set_sqm":
        await query.message.reply_text("Gebruik /sqm 80.")


def build_application(cfg: Config):
    app = Application.builder().token(cfg.TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("filters", filters))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("price", price))
    app.add_handler(CommandHandler("sqm", sqm))
    app.add_handler(CommandHandler("city", city))
    app.add_handler(CommandHandler("on", on))
    app.add_handler(CommandHandler("off", off))
    app.add_handler(CommandHandler("link", link))
    app.add_handler(CallbackQueryHandler(button))
    return app
