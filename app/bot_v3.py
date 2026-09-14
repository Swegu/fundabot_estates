from datetime import datetime, timezone

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters as tg_filters

from app import db, runtime_status
from app.config import Config

TEXT = {
    "en": {
        "welcome": "Welcome to the Funda property bot.",
        "choose_language": "Please choose your language:",
        "language_saved": "Language set to English.",
        "intro": "Configure your Funda search below. You can use the buttons or commands.",
        "location": "Location", "price": "Price", "area": "Living area", "rooms": "Rooms",
        "bedrooms": "Bedrooms", "year": "Construction year", "type": "Property type", "energy": "Energy label",
        "radius": "Radius", "filters": "My filters", "clear": "Clear filters", "language": "Language",
        "status": "Status", "test": "Test search", "start": "Start monitoring", "stop": "Stop monitoring",
        "all_locations": "all locations", "all_types": "all property types", "all_labels": "all labels", "no_limit": "no limit", "none": "none",
        "on": "active", "off": "off", "back": "Back", "cancel": "Cancel", "saved": "Filter updated.",
        "cleared": "Filters cleared.", "monitor_started": "Monitoring started.", "monitor_stopped": "Monitoring stopped.",
        "enter_range": "Enter MIN MAX. Example: {example}",
        "enter_location": "Enter one or more cities separated with +. Example: Rotterdam+Utrecht",
        "enter_type": "Enter property types separated with +. Example: house+apartment",
        "enter_energy": "Enter energy labels separated with +. Example: A+B+C",
        "enter_radius": "Enter radius in km: 0, 1, 2, 5, 10, 15, 30 or 50.",
        "invalid": "That value is not valid. Please try again.",
        "help": "Use the buttons to configure your search. Commands are also available with /help.",
        "link": "Funda search link:", "language_first": "Please choose a language first.",
        "dashboard": "Search dashboard", "funda": "Funda", "last_check": "Last check", "next_check": "Next check",
        "results": "Results", "errors": "Failures", "healthy": "reachable", "unhealthy": "temporarily unavailable", "unknown": "not checked yet",
        "no_error": "none", "test_available": "Test mode enabled", "test_unavailable": "Test mode is disabled",
        "updated": "Updated", "edit_hint": "Choose a filter below to change it.",
    },
    "nl": {
        "welcome": "Welkom bij de Funda koopbot.",
        "choose_language": "Kies je taal:",
        "language_saved": "Taal ingesteld op Nederlands.",
        "intro": "Stel hieronder je Funda-zoekopdracht in. Je kunt de knoppen of commando's gebruiken.",
        "location": "Locatie", "price": "Prijs", "area": "Woonoppervlak", "rooms": "Kamers",
        "bedrooms": "Slaapkamers", "year": "Bouwjaar", "type": "Woningtype", "energy": "Energielabel",
        "radius": "Straal", "filters": "Mijn filters", "clear": "Filters wissen", "language": "Taal",
        "status": "Status", "test": "Zoektest", "start": "Monitoring starten", "stop": "Monitoring stoppen",
        "all_locations": "alle locaties", "all_types": "alle woningtypen", "all_labels": "alle labels", "no_limit": "geen limiet", "none": "geen",
        "on": "actief", "off": "uit", "back": "Terug", "cancel": "Annuleren", "saved": "Filter bijgewerkt.",
        "cleared": "Filters gewist.", "monitor_started": "Monitoring gestart.", "monitor_stopped": "Monitoring gestopt.",
        "enter_range": "Voer MIN MAX in. Bijvoorbeeld: {example}",
        "enter_location": "Voer één of meer steden in, gescheiden met +. Bijvoorbeeld: Rotterdam+Utrecht",
        "enter_type": "Voer woningtypen in, gescheiden met +. Bijvoorbeeld: house+apartment",
        "enter_energy": "Voer energielabels in, gescheiden met +. Bijvoorbeeld: A+B+C",
        "enter_radius": "Voer straal in km in: 0, 1, 2, 5, 10, 15, 30 of 50.",
        "invalid": "Deze waarde is niet geldig. Probeer opnieuw.",
        "help": "Gebruik de knoppen om je zoekopdracht in te stellen. Commando's zijn ook beschikbaar via /help.",
        "link": "Funda zoeklink:", "language_first": "Kies eerst een taal.",
        "dashboard": "Zoekdashboard", "funda": "Funda", "last_check": "Laatste controle", "next_check": "Volgende controle",
        "results": "Resultaten", "errors": "Fouten", "healthy": "bereikbaar", "unhealthy": "tijdelijk niet bereikbaar", "unknown": "nog niet gecontroleerd",
        "no_error": "geen", "test_available": "Testmodus actief", "test_unavailable": "Testmodus staat uit",
        "updated": "Bijgewerkt", "edit_hint": "Kies hieronder een filter om het te wijzigen.",
    },
}


def default_search(chat_id, language=""):
    return {
        "chat_id": str(chat_id), "language": language, "min_price": 0, "max_price": 0,
        "min_sqm": 0, "max_sqm": 0, "min_rooms": 0, "max_rooms": 0,
        "min_bedrooms": 0, "max_bedrooms": 0, "min_year": 0, "max_year": 0,
        "radius_km": 0, "cities": [], "object_types": [], "energy_labels": [], "active": False,
    }


def get_search(chat_id):
    return db.get_search(Config.DB_PATH, str(chat_id)) or default_search(chat_id)


def language(s):
    return s.get("language") if s.get("language") in TEXT else ""


def t(s, key, **kwargs):
    lang = language(s) or "en"
    return TEXT[lang][key].format(**kwargs)


def format_value(value, suffix="", lang="en"):
    return TEXT[lang]["none"] if not value else f"{value}{suffix}"


def main_keyboard(s):
    lang = language(s) or "en"
    buttons = [
        [InlineKeyboardButton(f"📍 {t(s, 'location')}: {format_list(s['cities'], TEXT[lang]['all_locations'])}", callback_data="edit_city")],
        [InlineKeyboardButton(f"💰 {t(s, 'price')}: {format_price(s)}", callback_data="edit_price")],
        [InlineKeyboardButton(f"📐 {t(s, 'area')}: {format_range(s['min_sqm'], s['max_sqm'], ' m²', lang)}", callback_data="edit_sqm")],
        [InlineKeyboardButton(f"🚪 {t(s, 'rooms')}: {format_range(s['min_rooms'], s['max_rooms'], '', lang)}", callback_data="edit_rooms"), InlineKeyboardButton(f"🛏 {t(s, 'bedrooms')}: {format_range(s['min_bedrooms'], s['max_bedrooms'], '', lang)}", callback_data="edit_bedrooms")],
        [InlineKeyboardButton(f"🏗 {t(s, 'year')}: {format_range(s['min_year'], s['max_year'], '', lang)}", callback_data="edit_year")],
        [InlineKeyboardButton(f"🏡 {t(s, 'type')}: {format_list(s['object_types'], TEXT[lang]['all_types'])}", callback_data="edit_type")],
        [InlineKeyboardButton(f"⚡ {t(s, 'energy')}: {format_list(s['energy_labels'], TEXT[lang]['all_labels'])}", callback_data="edit_energy"), InlineKeyboardButton(f"📏 {t(s, 'radius')}: {format_value(s['radius_km'], ' km', lang)}", callback_data="edit_radius")],
        [InlineKeyboardButton(f"📊 {t(s, 'status')}", callback_data="status"), InlineKeyboardButton(f"🔎 {t(s, 'filters')}", callback_data="show_filters")],
        [InlineKeyboardButton(f"🧪 {t(s, 'test')}", callback_data="test"), InlineKeyboardButton(f"🌐 {t(s, 'language')}", callback_data="choose_language")],
        [InlineKeyboardButton(f"🧹 {t(s, 'clear')}", callback_data="clear")],
        [InlineKeyboardButton(f"{'🔴 ' + t(s, 'stop') if s['active'] else '🟢 ' + t(s, 'start')}", callback_data="toggle_monitoring")],
    ]
    return InlineKeyboardMarkup(buttons)


def format_list(values, empty):
    return ", ".join(values) if values else empty


def format_price(s):
    if not s["min_price"] and not s["max_price"]:
        return TEXT[language(s) or "en"]["no_limit"]
    low = f"€{s['min_price']:,}".replace(",", ".") if s["min_price"] else "0"
    high = f"€{s['max_price']:,}".replace(",", ".") if s["max_price"] else "∞"
    return f"{low} – {high}"


def format_range(low, high, suffix, lang):
    if not low and not high:
        return TEXT[lang]["none"]
    a = str(low) if low else "0"
    b = str(high) if high else "∞"
    return f"{a} – {b}{suffix}"


def dashboard(s):
    lang = language(s) or "en"
    state = runtime_status.get(s["chat_id"])
    funda_state = TEXT[lang]["healthy"] if state["funda_ok"] is True else TEXT[lang]["unhealthy"] if state["funda_ok"] is False else TEXT[lang]["unknown"]
    last = fmt_time(state["last_success"])
    nxt = fmt_time(state["next_run"])
    active = f"🟢 {TEXT[lang]['on']}" if s["active"] else f"🔴 {TEXT[lang]['off']}"
    error = state["last_error"] or TEXT[lang]["no_error"]
    return (
        f"🏠 *{TEXT[lang]['dashboard']}*\n\n"
        f"📍 {TEXT[lang]['location']}: {format_list(s['cities'], TEXT[lang]['all_locations'])}\n"
        f"💰 {TEXT[lang]['price']}: {format_price(s)}\n"
        f"📐 {TEXT[lang]['area']}: {format_range(s['min_sqm'], s['max_sqm'], ' m²', lang)}\n"
        f"🚪 {TEXT[lang]['rooms']}: {format_range(s['min_rooms'], s['max_rooms'], '', lang)}\n"
        f"🛏 {TEXT[lang]['bedrooms']}: {format_range(s['min_bedrooms'], s['max_bedrooms'], '', lang)}\n"
        f"🏗 {TEXT[lang]['year']}: {format_range(s['min_year'], s['max_year'], '', lang)}\n"
        f"🏡 {TEXT[lang]['type']}: {format_list(s['object_types'], TEXT[lang]['all_types'])}\n"
        f"⚡ {TEXT[lang]['energy']}: {format_list(s['energy_labels'], TEXT[lang]['all_labels'])}\n"
        f"📏 {TEXT[lang]['radius']}: {format_value(s['radius_km'], ' km', lang)}\n\n"
        f"{active}\n"
        f"🌐 {TEXT[lang]['funda']}: {funda_state}\n"
        f"🕐 {TEXT[lang]['last_check']}: {last}\n"
        f"⏭️ {TEXT[lang]['next_check']}: {nxt}\n"
        f"📦 {TEXT[lang]['results']}: {state['result_count'] if state['result_count'] is not None else TEXT[lang]['none']}\n"
        f"⚠️ {TEXT[lang]['errors']}: {state['failures']}"
        + (f"\n📝 {state['last_error'][:180]}" if state['last_error'] else "")
    )


def fmt_time(value):
    if not value:
        return "—"
    if isinstance(value, datetime):
        return value.astimezone().strftime("%H:%M")
    return datetime.fromtimestamp(value).astimezone().strftime("%H:%M")


def language_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🇳🇱 Nederlands", callback_data="language_nl"), InlineKeyboardButton("🇬🇧 English", callback_data="language_en")]])


def cancel_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel / Annuleren", callback_data="cancel_edit")]])


def require_language(update):
    s = get_search(update.effective_chat.id)
    return s if language(s) else None


async def start(update, context):
    s = get_search(update.effective_chat.id)
    if not language(s):
        await update.message.reply_text("Welcome / Welkom!\n\nPlease choose your language / Kies je taal:", reply_markup=language_keyboard())
        return
    await update.message.reply_text(t(s, "welcome") + "\n\n" + t(s, "intro") + "\n\n" + dashboard(s), parse_mode="Markdown", reply_markup=main_keyboard(s))


async def choose_language_message(message):
    await message.reply_text("Please choose your language / Kies je taal:", reply_markup=language_keyboard())


async def filters_command(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    await update.message.reply_text(dashboard(s), parse_mode="Markdown", reply_markup=main_keyboard(s))


async def status_command(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    await update.message.reply_text(dashboard(s), parse_mode="Markdown", reply_markup=main_keyboard(s))


async def help_command(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    text = t(s, "help") + "\n\n/city Rotterdam+Utrecht\n/price 300000 500000\n/sqm 80 150\n/rooms 3 6\n/bedrooms 2 4\n/year 1990 2026\n/type house+apartment\n/energy A+B+C\n/radius 10\n/filters\n/status\n/on\n/off\n/link"
    await update.message.reply_text(text)


def parse_range(args, label, s):
    if len(args) != 2:
        raise ValueError
    a, b = int(args[0]), int(args[1])
    if a < 0 or b < 0 or (b and a > b):
        raise ValueError
    return a, b


async def save_range(update, context, key_min, key_max, label):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    try:
        a, b = parse_range(context.args, label, s)
    except (ValueError, TypeError):
        await update.message.reply_text(t(s, "invalid")); return
    s[key_min], s[key_max] = a, b
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def price(update, context): await save_range(update, context, "min_price", "max_price", "price")
async def sqm(update, context): await save_range(update, context, "min_sqm", "max_sqm", "sqm")
async def rooms(update, context): await save_range(update, context, "min_rooms", "max_rooms", "rooms")
async def bedrooms(update, context): await save_range(update, context, "min_bedrooms", "max_bedrooms", "bedrooms")
async def year(update, context): await save_range(update, context, "min_year", "max_year", "year")


async def city(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    s["cities"] = [x.strip().lower() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def type_command(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    s["object_types"] = [x.strip().lower() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def energy(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    s["energy_labels"] = [x.strip().upper() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def radius(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    try:
        value = int(context.args[0])
        if value not in (0, 1, 2, 5, 10, 15, 30, 50): raise ValueError
    except (ValueError, IndexError):
        await update.message.reply_text(t(s, "invalid")); return
    s["radius_km"] = value
    db.save_search(Config.DB_PATH, update.effective_chat.id, s); await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def clear(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    fresh = default_search(update.effective_chat.id, s["language"])
    db.save_search(Config.DB_PATH, update.effective_chat.id, fresh)
    await update.message.reply_text(t(fresh, "cleared"), reply_markup=main_keyboard(fresh))


async def set_monitoring(update, active):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    s["active"] = active
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await update.message.reply_text(t(s, "monitor_started" if active else "monitor_stopped"), reply_markup=main_keyboard(s))


async def on(update, context): await set_monitoring(update, True)
async def off(update, context): await set_monitoring(update, False)


async def link(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    location = "+".join(s["cities"])
    base = "https://www.funda.nl/zoeken/koop/"
    await update.message.reply_text(t(s, "link") + "\n" + base + (location + "/" if location else ""), disable_web_page_preview=True)


async def language_command(update, context): await choose_language_message(update.message)


def pending_prompt(s, action):
    prompts = {
        "city": "city", "price": ("range", "300000 500000"), "sqm": ("range", "80 150"), "rooms": ("range", "3 6"),
        "bedrooms": ("range", "2 4"), "year": ("range", "1990 2026"), "type": "type", "energy": "energy", "radius": "radius",
    }
    p = prompts[action]
    if p == "city": return t(s, "enter_location")
    if p == "type": return t(s, "enter_type")
    if p == "energy": return t(s, "enter_energy")
    if p == "radius": return t(s, "enter_radius")
    return t(s, "enter_range", example=p[1])


async def run_test(update, context):
    if not Config.TEST_MODE:
        s = require_language(update)
        if s: await update.message.reply_text(t(s, "test_unavailable"))
        return
    from app.test_bot import test_command
    await test_command(update, context)


async def button(update, context):
    q = update.callback_query
    await q.answer()
    chat_id = q.message.chat.id

    if q.data in ("language_nl", "language_en"):
        selected = q.data.split("_", 1)[1]
        s = get_search(chat_id); s["language"] = selected
        db.save_search(Config.DB_PATH, chat_id, s)
        await q.edit_message_text(TEXT[selected]["language_saved"] + "\n\n" + TEXT[selected]["intro"] + "\n\n" + dashboard(s), parse_mode="Markdown", reply_markup=main_keyboard(s))
        return

    s = get_search(chat_id)
    if not language(s):
        await choose_language_message(q.message); return

    if q.data == "choose_language":
        await choose_language_message(q.message); return
    if q.data == "show_filters" or q.data == "status":
        await q.edit_message_text(dashboard(s), parse_mode="Markdown", reply_markup=main_keyboard(s)); return
    if q.data == "clear":
        s = default_search(chat_id, s["language"]); db.save_search(Config.DB_PATH, chat_id, s)
        await q.edit_message_text(t(s, "cleared"), reply_markup=main_keyboard(s)); return
    if q.data == "toggle_monitoring":
        s["active"] = not s["active"]; db.save_search(Config.DB_PATH, chat_id, s)
        await q.edit_message_text(dashboard(s), parse_mode="Markdown", reply_markup=main_keyboard(s)); return
    if q.data == "test":
        await run_test(q.message, context); return
    if q.data == "cancel_edit":
        context.user_data.pop("pending_filter", None)
        await q.edit_message_text(dashboard(s), parse_mode="Markdown", reply_markup=main_keyboard(s)); return

    actions = {"edit_city":"city", "edit_price":"price", "edit_sqm":"sqm", "edit_rooms":"rooms", "edit_bedrooms":"bedrooms", "edit_year":"year", "edit_type":"type", "edit_energy":"energy", "edit_radius":"radius"}
    action = actions.get(q.data)
    if action:
        context.user_data["pending_filter"] = action
        await q.message.reply_text(pending_prompt(s, action), reply_markup=cancel_keyboard())


async def text_input(update, context):
    s = require_language(update)
    if not s:
        await choose_language_message(update.message); return
    action = context.user_data.pop("pending_filter", None)
    if not action:
        await update.message.reply_text(t(s, "help"), reply_markup=main_keyboard(s)); return
    value = update.message.text.strip()
    try:
        if action == "city":
            s["cities"] = [x.strip().lower() for x in value.replace(",", "+").split("+") if x.strip()]
        elif action == "type":
            s["object_types"] = [x.strip().lower() for x in value.replace(",", "+").split("+") if x.strip()]
        elif action == "energy":
            s["energy_labels"] = [x.strip().upper() for x in value.replace(",", "+").split("+") if x.strip()]
        elif action == "radius":
            v = int(value)
            if v not in (0,1,2,5,10,15,30,50): raise ValueError
            s["radius_km"] = v
        else:
            parts = value.replace(",", " ").split(); a,b = parse_range(parts, action, s)
            keys = {"price":("min_price","max_price"), "sqm":("min_sqm","max_sqm"), "rooms":("min_rooms","max_rooms"), "bedrooms":("min_bedrooms","max_bedrooms"), "year":("min_year","max_year")}
            s[keys[action][0]], s[keys[action][1]] = a,b
    except (ValueError, TypeError):
        context.user_data["pending_filter"] = action
        await update.message.reply_text(t(s, "invalid") + "\n\n" + pending_prompt(s, action), reply_markup=cancel_keyboard()); return
    db.save_search(Config.DB_PATH, update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


def build_application(cfg):
    app = Application.builder().token(cfg.TELEGRAM_BOT_TOKEN).build()
    handlers = {"start":start,"help":help_command,"filters":filters_command,"status":status_command,"language":language_command,"price":price,"sqm":sqm,"rooms":rooms,"bedrooms":bedrooms,"year":year,"city":city,"type":type_command,"energy":energy,"radius":radius,"clear":clear,"on":on,"off":off,"link":link,"test":run_test}
    for command, handler in handlers.items(): app.add_handler(CommandHandler(command, handler))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(tg_filters.TEXT & ~tg_filters.COMMAND, text_input))
    return app
