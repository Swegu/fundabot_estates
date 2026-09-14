from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from app import db
from app.config import Config


def default_search(chat_id):
    return {
        "chat_id": str(chat_id), "min_price": 0, "max_price": 0, "min_sqm": 0, "max_sqm": 0,
        "min_rooms": 0, "max_rooms": 0, "min_bedrooms": 0, "max_bedrooms": 0,
        "min_year": 0, "max_year": 0, "radius_km": 0, "cities": [], "object_types": [],
        "energy_labels": [], "active": True,
    }


def get_search(chat_id):
    return db.get_search(Config.DB_PATH, str(chat_id)) or default_search(chat_id)


def fmt(v, suffix=""):
    return "geen" if not v else f"{v}{suffix}"


def summary(s):
    locations = ", ".join(s["cities"]) if s["cities"] else "alle locaties"
    types = ", ".join(s["object_types"]) if s["object_types"] else "alle woningtypen"
    labels = ", ".join(s["energy_labels"]) if s["energy_labels"] else "alle labels"
    price = f"€{s['min_price']:,} – €{s['max_price']:,}".replace(",", ".") if s["min_price"] or s["max_price"] else "geen limiet"
    return (
        "🏠 *Funda koop zoeken*\n\n"
        f"📍 Locatie: {locations}\n"
        f"📏 Straal: {fmt(s['radius_km'], ' km')}\n"
        f"💰 Prijs: {price}\n"
        f"📐 Wonen: {fmt(s['min_sqm'], ' m²')} – {fmt(s['max_sqm'], ' m²')}\n"
        f"🚪 Kamers: {fmt(s['min_rooms'])} – {fmt(s['max_rooms'])}\n"
        f"🛏 Slaapkamers: {fmt(s['min_bedrooms'])} – {fmt(s['max_bedrooms'])}\n"
        f"🏗 Bouwjaar: {fmt(s['min_year'])} – {fmt(s['max_year'])}\n"
        f"🏡 Type: {types}\n"
        f"⚡ Energielabel: {labels}\n"
        f"▶️ Monitoring: {'aan' if s['active'] else 'uit'}"
    )


def keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📍 Locatie", callback_data="help_city"), InlineKeyboardButton("💰 Prijs", callback_data="help_price")],
        [InlineKeyboardButton("📐 Woonoppervlak", callback_data="help_sqm"), InlineKeyboardButton("🚪 Kamers", callback_data="help_rooms")],
        [InlineKeyboardButton("🛏 Slaapkamers", callback_data="help_bedrooms"), InlineKeyboardButton("🏗 Bouwjaar", callback_data="help_year")],
        [InlineKeyboardButton("🏡 Woningtype", callback_data="help_type"), InlineKeyboardButton("⚡ Energielabel", callback_data="help_energy")],
        [InlineKeyboardButton("📏 Straal", callback_data="help_radius"), InlineKeyboardButton("▶️ Aan/uit", callback_data="toggle")],
    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Welkom bij de Funda koopbot. Stel je filters in met /filters of de commando's hieronder.", reply_markup=keyboard())


async def filters(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(summary(get_search(update.effective_chat.id)), parse_mode="Markdown", reply_markup=keyboard())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "*Filters instellen*\n\n"
        "/city Rotterdam+Utrecht\n"
        "/price 300000 500000\n"
        "/sqm 80 150\n"
        "/rooms 3 6\n"
        "/bedrooms 2 4\n"
        "/year 1990 2026\n"
        "/type house+apartment\n"
        "/energy A+B+C\n"
        "/radius 10\n\n"
        "Gebruik 0 om een limiet te wissen.\n"
        "/clear wist alle filters.\n/on en /off zetten monitoring aan/uit.\n/link toont een Funda zoeklink.",
        parse_mode="Markdown",
    )


def parse_range(args, label):
    if len(args) != 2:
        raise ValueError(f"Gebruik /{label} MIN MAX")
    a, b = int(args[0]), int(args[1])
    if a < 0 or b < 0 or (b and a > b):
        raise ValueError(f"Ongeldige {label}-waarden")
    return a, b


async def set_range(update, context, key_min, key_max, label):
    try:
        a, b = parse_range(context.args, label)
    except ValueError as exc:
        await update.message.reply_text(str(exc)); return
    s = get_search(update.effective_chat.id); s[key_min], s[key_max] = a, b
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await filters(update, context)


async def price(update, context): await set_range(update, context, "min_price", "max_price", "price")
async def sqm(update, context): await set_range(update, context, "min_sqm", "max_sqm", "sqm")
async def rooms(update, context): await set_range(update, context, "min_rooms", "max_rooms", "rooms")
async def bedrooms(update, context): await set_range(update, context, "min_bedrooms", "max_bedrooms", "bedrooms")
async def year(update, context): await set_range(update, context, "min_year", "max_year", "year")


async def city(update, context):
    s = get_search(update.effective_chat.id)
    s["cities"] = [x.strip().lower() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await filters(update, context)


async def type_command(update, context):
    s = get_search(update.effective_chat.id)
    s["object_types"] = [x.strip().lower() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await filters(update, context)


async def energy(update, context):
    s = get_search(update.effective_chat.id)
    s["energy_labels"] = [x.strip().upper() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await filters(update, context)


async def radius(update, context):
    try:
        value = int(context.args[0]); assert value in (0, 1, 2, 5, 10, 15, 30, 50)
    except (ValueError, IndexError, AssertionError):
        await update.message.reply_text("Gebruik /radius 0, 1, 2, 5, 10, 15, 30 of 50. Radius vereist exact één locatie."); return
    s = get_search(update.effective_chat.id); s["radius_km"] = value
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await filters(update, context)


async def clear(update, context):
    s = default_search(update.effective_chat.id); db.save_search(Config.DB_PATH, update.effective_chat.id, s); await filters(update, context)


async def on(update, context):
    s = get_search(update.effective_chat.id); s["active"] = True
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await filters(update, context)


async def off(update, context):
    s = get_search(update.effective_chat.id); s["active"] = False
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await filters(update, context)


async def link(update, context):
    s = get_search(update.effective_chat.id)
    location = "+".join(s["cities"])
    base = "https://www.funda.nl/zoeken/koop/"
    await update.message.reply_text(base + (location + "/" if location else ""), disable_web_page_preview=True)


async def status(update, context):
    await filters(update, context)


async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    if q.data == "toggle":
        s = get_search(q.message.chat.id); s["active"] = not s["active"]
        db.save_search(Config.DB_PATH, q.message.chat.id, s)
        await q.edit_message_text(summary(s), parse_mode="Markdown", reply_markup=keyboard()); return
    prompts = {
        "help_city": "/city Rotterdam+Utrecht", "help_price": "/price 300000 500000",
        "help_sqm": "/sqm 80 150", "help_rooms": "/rooms 3 6", "help_bedrooms": "/bedrooms 2 4",
        "help_year": "/year 1990 2026", "help_type": "/type house+apartment", "help_energy": "/energy A+B+C",
        "help_radius": "/radius 10",
    }
    await q.message.reply_text(f"Gebruik bijvoorbeeld: {prompts[q.data]}")


def build_application(cfg):
    app = Application.builder().token(cfg.TELEGRAM_BOT_TOKEN).build()
    handlers = {
        "start": start, "help": help_command, "filters": filters, "status": status, "price": price, "sqm": sqm,
        "rooms": rooms, "bedrooms": bedrooms, "year": year, "city": city, "type": type_command,
        "energy": energy, "radius": radius, "clear": clear, "on": on, "off": off, "link": link,
    }
    for command, handler in handlers.items(): app.add_handler(CommandHandler(command, handler))
    app.add_handler(CallbackQueryHandler(button))
    return app
