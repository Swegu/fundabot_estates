from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from app import db
from app.config import Config


TEXT = {
    "en": {
        "welcome": "Welcome to the Funda property bot. First, choose your language.",
        "language_prompt": "Please choose your language:",
        "language_saved": "Language set to English.",
        "filters_intro": "Set your filters with /filters or the commands below.",
        "no_language": "Please choose a language first.",
        "filters": "Filters",
        "location": "Location",
        "price": "Price",
        "area": "Living area",
        "rooms": "Rooms",
        "bedrooms": "Bedrooms",
        "year": "Construction year",
        "type": "Property type",
        "energy": "Energy label",
        "radius": "Radius",
        "toggle": "On/off",
        "all_locations": "all locations",
        "all_types": "all property types",
        "all_labels": "all labels",
        "no_limit": "no limit",
        "monitoring": "Monitoring",
        "on": "on",
        "off": "off",
        "help_title": "Filters",
        "clear_help": "Use 0 to remove a limit.",
        "clear": "/clear removes all filters.",
        "monitor_help": "/on and /off enable or disable monitoring.",
        "link_help": "/link shows a Funda search link.",
        "language_help": "/language lets you change the language.",
        "range_usage": "Use /{label} MIN MAX",
        "invalid_values": "Invalid {label} values.",
        "radius_usage": "Use /radius 0, 1, 2, 5, 10, 15, 30 or 50. Radius requires exactly one location.",
        "example": "For example: {value}",
        "link": "Funda search link:",
    },
    "nl": {
        "welcome": "Welkom bij de Funda koopbot. Kies eerst je taal.",
        "language_prompt": "Kies je taal:",
        "language_saved": "Taal ingesteld op Nederlands.",
        "filters_intro": "Stel je filters in met /filters of de commando's hieronder.",
        "no_language": "Kies eerst een taal.",
        "filters": "Filters",
        "location": "Locatie",
        "price": "Prijs",
        "area": "Woonoppervlak",
        "rooms": "Kamers",
        "bedrooms": "Slaapkamers",
        "year": "Bouwjaar",
        "type": "Woningtype",
        "energy": "Energielabel",
        "radius": "Straal",
        "toggle": "Aan/uit",
        "all_locations": "alle locaties",
        "all_types": "alle woningtypen",
        "all_labels": "alle labels",
        "no_limit": "geen limiet",
        "monitoring": "Monitoring",
        "on": "aan",
        "off": "uit",
        "help_title": "Filters instellen",
        "clear_help": "Gebruik 0 om een limiet te wissen.",
        "clear": "/clear wist alle filters.",
        "monitor_help": "/on en /off zetten monitoring aan/uit.",
        "link_help": "/link toont een Funda zoeklink.",
        "language_help": "/language laat je de taal wijzigen.",
        "range_usage": "Gebruik /{label} MIN MAX",
        "invalid_values": "Ongeldige {label}-waarden.",
        "radius_usage": "Gebruik /radius 0, 1, 2, 5, 10, 15, 30 of 50. Radius vereist exact één locatie.",
        "example": "Bijvoorbeeld: {value}",
        "link": "Funda zoeklink:",
    },
}


def default_search(chat_id, language=""):
    return {
        "chat_id": str(chat_id), "language": language,
        "min_price": 0, "max_price": 0, "min_sqm": 0, "max_sqm": 0,
        "min_rooms": 0, "max_rooms": 0, "min_bedrooms": 0, "max_bedrooms": 0,
        "min_year": 0, "max_year": 0, "radius_km": 0, "cities": [], "object_types": [],
        "energy_labels": [], "active": True,
    }


def get_search(chat_id):
    return db.get_search(Config.DB_PATH, str(chat_id)) or default_search(chat_id)


def lang(search):
    return search.get("language") if search.get("language") in TEXT else "nl"


def t(search, key, **kwargs):
    return TEXT[lang(search)][key].format(**kwargs)


def language_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🇳🇱 Nederlands", callback_data="language_nl"),
         InlineKeyboardButton("🇬🇧 English", callback_data="language_en")]
    ])


def fmt(v, suffix="", language="nl"):
    return "none" if language == "en" and not v else "geen" if not v else f"{v}{suffix}"


def summary(s):
    locations = ", ".join(s["cities"]) if s["cities"] else t(s, "all_locations")
    types = ", ".join(s["object_types"]) if s["object_types"] else t(s, "all_types")
    labels = ", ".join(s["energy_labels"]) if s["energy_labels"] else t(s, "all_labels")
    price = f"€{s['min_price']:,} – €{s['max_price']:,}".replace(",", ".") if s["min_price"] or s["max_price"] else t(s, "no_limit")
    language = lang(s)
    return (
        f"🏠 *Funda {'property search' if language == 'en' else 'koop zoeken'}*\n\n"
        f"📍 {t(s, 'location')}: {locations}\n"
        f"📏 {t(s, 'radius')}: {fmt(s['radius_km'], ' km', language)}\n"
        f"💰 {t(s, 'price')}: {price}\n"
        f"📐 {t(s, 'area')}: {fmt(s['min_sqm'], ' m²', language)} – {fmt(s['max_sqm'], ' m²', language)}\n"
        f"🚪 {t(s, 'rooms')}: {fmt(s['min_rooms'], '', language)} – {fmt(s['max_rooms'], '', language)}\n"
        f"🛏 {t(s, 'bedrooms')}: {fmt(s['min_bedrooms'], '', language)} – {fmt(s['max_bedrooms'], '', language)}\n"
        f"🏗 {t(s, 'year')}: {fmt(s['min_year'], '', language)} – {fmt(s['max_year'], '', language)}\n"
        f"🏡 {t(s, 'type')}: {types}\n"
        f"⚡ {t(s, 'energy')}: {labels}\n"
        f"▶️ {t(s, 'monitoring')}: {t(s, 'on') if s['active'] else t(s, 'off')}"
    )


def keyboard(s):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"📍 {t(s, 'location')}", callback_data="help_city"), InlineKeyboardButton(f"💰 {t(s, 'price')}", callback_data="help_price")],
        [InlineKeyboardButton(f"📐 {t(s, 'area')}", callback_data="help_sqm"), InlineKeyboardButton(f"🚪 {t(s, 'rooms')}", callback_data="help_rooms")],
        [InlineKeyboardButton(f"🛏 {t(s, 'bedrooms')}", callback_data="help_bedrooms"), InlineKeyboardButton(f"🏗 {t(s, 'year')}", callback_data="help_year")],
        [InlineKeyboardButton(f"🏡 {t(s, 'type')}", callback_data="help_type"), InlineKeyboardButton(f"⚡ {t(s, 'energy')}", callback_data="help_energy")],
        [InlineKeyboardButton(f"📏 {t(s, 'radius')}", callback_data="help_radius"), InlineKeyboardButton(f"▶️ {t(s, 'toggle')}", callback_data="toggle")],
        [InlineKeyboardButton("🌐 Language / Taal", callback_data="choose_language")],
    ])


async def choose_language(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message or update.callback_query.message
    await message.reply_text("Please choose your language / Kies je taal:", reply_markup=language_keyboard())


async def require_language(update: Update):
    chat_id = update.effective_chat.id
    s = get_search(chat_id)
    if s.get("language") not in TEXT:
        await choose_language(update, None)
        return None
    return s


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = get_search(update.effective_chat.id)
    if s.get("language") not in TEXT:
        await update.message.reply_text(t({"language": "nl"}, "welcome"), reply_markup=language_keyboard())
        return
    await update.message.reply_text(t(s, "welcome") + "\n\n" + t(s, "filters_intro"), reply_markup=keyboard(s))


async def filters(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = await require_language(update)
    if not s:
        return
    await update.message.reply_text(summary(s), parse_mode="Markdown", reply_markup=keyboard(s))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = await require_language(update)
    if not s:
        return
    language = lang(s)
    lines = [
        f"*{t(s, 'help_title')}*\n",
        "/city Rotterdam+Utrecht",
        "/price 300000 500000",
        "/sqm 80 150",
        "/rooms 3 6",
        "/bedrooms 2 4",
        "/year 1990 2026",
        "/type house+apartment",
        "/energy A+B+C",
        "/radius 10",
        f"\n{t(s, 'clear_help')}\n{t(s, 'clear')}\n{t(s, 'monitor_help')}\n{t(s, 'link_help')}\n{t(s, 'language_help')}",
    ]
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


def parse_range(args, label, search):
    if len(args) != 2:
        raise ValueError(t(search, "range_usage", label=label))
    a, b = int(args[0]), int(args[1])
    if a < 0 or b < 0 or (b and a > b):
        raise ValueError(t(search, "invalid_values", label=label))
    return a, b


async def set_range(update, context, key_min, key_max, label):
    s = await require_language(update)
    if not s:
        return
    try:
        a, b = parse_range(context.args, label, s)
    except (ValueError, TypeError) as exc:
        await update.message.reply_text(str(exc))
        return
    s[key_min], s[key_max] = a, b
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def price(update, context): await set_range(update, context, "min_price", "max_price", "price")
async def sqm(update, context): await set_range(update, context, "min_sqm", "max_sqm", "sqm")
async def rooms(update, context): await set_range(update, context, "min_rooms", "max_rooms", "rooms")
async def bedrooms(update, context): await set_range(update, context, "min_bedrooms", "max_bedrooms", "bedrooms")
async def year(update, context): await set_range(update, context, "min_year", "max_year", "year")


async def city(update, context):
    s = await require_language(update)
    if not s:
        return
    s["cities"] = [x.strip().lower() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def type_command(update, context):
    s = await require_language(update)
    if not s:
        return
    s["object_types"] = [x.strip().lower() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def energy(update, context):
    s = await require_language(update)
    if not s:
        return
    s["energy_labels"] = [x.strip().upper() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def radius(update, context):
    s = await require_language(update)
    if not s:
        return
    try:
        value = int(context.args[0])
        assert value in (0, 1, 2, 5, 10, 15, 30, 50)
    except (ValueError, IndexError, AssertionError):
        await update.message.reply_text(t(s, "radius_usage"))
        return
    s["radius_km"] = value
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def clear(update, context):
    s = await require_language(update)
    if not s:
        return
    new_search = default_search(update.effective_chat.id, s["language"])
    db.save_search(Config.DB_PATH, update.effective_chat.id, new_search)
    await filters(update, context)


async def on(update, context):
    s = await require_language(update)
    if not s:
        return
    s["active"] = True
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def off(update, context):
    s = await require_language(update)
    if not s:
        return
    s["active"] = False
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await filters(update, context)


async def link(update, context):
    s = await require_language(update)
    if not s:
        return
    location = "+".join(s["cities"])
    base = "https://www.funda.nl/zoeken/koop/"
    await update.message.reply_text(t(s, "link") + "\n" + base + (location + "/" if location else ""), disable_web_page_preview=True)


async def status(update, context):
    await filters(update, context)


async def language_command(update, context):
    await choose_language(update, context)


async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if q.data in ("language_nl", "language_en"):
        selected = q.data.split("_", 1)[1]
        s = get_search(q.message.chat.id)
        s["language"] = selected
        db.save_search(Config.DB_PATH, q.message.chat.id, s)
        await q.edit_message_text(
            TEXT[selected]["language_saved"] + "\n\n" + TEXT[selected]["filters_intro"],
            reply_markup=keyboard(s),
        )
        return

    if q.data == "choose_language":
        await q.message.reply_text("Please choose your language / Kies je taal:", reply_markup=language_keyboard())
        return

    s = get_search(q.message.chat.id)
    if s.get("language") not in TEXT:
        await q.message.reply_text("Please choose your language / Kies je taal:", reply_markup=language_keyboard())
        return

    if q.data == "toggle":
        s["active"] = not s["active"]
        db.save_search(Config.DB_PATH, q.message.chat.id, s)
        await q.edit_message_text(summary(s), parse_mode="Markdown", reply_markup=keyboard(s))
        return

    prompts = {
        "help_city": "/city Rotterdam+Utrecht",
        "help_price": "/price 300000 500000",
        "help_sqm": "/sqm 80 150",
        "help_rooms": "/rooms 3 6",
        "help_bedrooms": "/bedrooms 2 4",
        "help_year": "/year 1990 2026",
        "help_type": "/type house+apartment",
        "help_energy": "/energy A+B+C",
        "help_radius": "/radius 10",
    }
    if q.data in prompts:
        await q.message.reply_text(t(s, "example", value=prompts[q.data]))


def build_application(cfg):
    app = Application.builder().token(cfg.TELEGRAM_BOT_TOKEN).build()
    handlers = {
        "start": start, "help": help_command, "filters": filters, "status": status, "language": language_command,
        "price": price, "sqm": sqm, "rooms": rooms, "bedrooms": bedrooms, "year": year, "city": city,
        "type": type_command, "energy": energy, "radius": radius, "clear": clear, "on": on, "off": off, "link": link,
    }
    for command, handler in handlers.items():
        app.add_handler(CommandHandler(command, handler))
    app.add_handler(CallbackQueryHandler(button))
    return app
