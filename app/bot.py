import asyncio
import html
import logging
import re
from datetime import UTC, datetime, timedelta

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    TypeHandler,
)
from telegram.ext import filters as tg_filters

from app import db, funda, notifier, runtime_status, test_data
from app.funda import build_funda_link

logger = logging.getLogger("bot")

MAX_CHECK_MESSAGES = 5
CHECK_MESSAGE_DELAY = 0.3

RADIUS_OPTIONS = (0, 1, 2, 5, 10, 15, 30, 50)
PUBLICATION_OPTIONS = (0, 1, 3, 5, 10, 30)
PROPERTY_TYPE_OPTIONS = ("house", "apartment")
ENERGY_LABEL_OPTIONS = ("A++++", "A+++", "A++", "A+", "A", "B", "C", "D", "E", "F", "G")

BOT_COMMANDS = [
    BotCommand("start", "Open menu / choose language"),
    BotCommand("filters", "Show current search filters"),
    BotCommand("check", "Check for new listings now"),
    BotCommand("status", "Show monitoring health status"),
    BotCommand("link", "Get Funda search link"),
    BotCommand("on", "Start monitoring"),
    BotCommand("off", "Stop monitoring"),
    BotCommand("clear", "Clear all filters"),
    BotCommand("language", "Change language"),
    BotCommand("help", "Show all commands"),
]

TEXT = {
    "en": {
        "welcome": "Welcome to the Funda property bot.",
        "choose_language": "Please choose your language:",
        "language_saved": "Language set to English.",
        "filters_intro": "Configure your Funda search below. You can use the buttons or commands.",
        "location": "Location", "price": "Price", "area": "Living area", "rooms": "Rooms",
        "bedrooms": "Bedrooms", "year": "Construction year", "type": "Property type",
        "energy": "Energy label", "radius": "Radius", "publication": "Posted within", "language": "Language",
        "start_monitoring": "Start monitoring", "stop_monitoring": "Stop monitoring",
        "filters": "My filters", "clear": "Clear filters", "all_locations": "all locations",
        "all_types": "all property types", "all_labels": "all labels", "no_limit": "no limit",
        "all_posted": "any age", "monitoring": "Monitoring", "on": "on", "off": "off", "none": "none",
        "back": "Back", "save": "Save", "cancel": "Cancel", "done": "Done", "change_language": "Change language",
        "enter_range": "Enter MIN MAX (supports e.g. 300k 500k or 0 for no limit). Example: {example}",
        "enter_location": "Enter one or more cities separated with +. Example: Rotterdam+Utrecht",
        "enter_type": "Toggle property types below, or type them separated with + (e.g. house+apartment):",
        "enter_energy": "Toggle energy labels below, or type them separated with + (e.g. A+B+C):",
        "enter_radius": "Choose search radius in km:",
        "enter_publication": "Choose posted within:",
        "invalid": "That value is not valid. Please try again.",
        "range_usage": "Use /{label} MIN MAX",
        "saved": "Filter updated.",
        "cancelled": "Cancelled.",
        "confirm_clear_prompt": "Are you sure you want to clear all filters?",
        "confirm_clear_yes": "Yes, clear all",
        "monitor_started": "Monitoring started.",
        "monitor_stopped": "Monitoring stopped.",
        "nothing_to_clear": "Filters cleared.",
        "help": "Use the buttons to configure your search. Commands are also available below:",
        "link": "Funda search link:",
        "language_first": "Please choose a language first.",
        "status_button": "Status",
        "link_button": "Funda link",
        "check_button": "Check now",
        "checking": "🔄 Checking Funda for new listings…",
        "check_none": "✅ No new listings found for your current filters.",
        "check_found": "🏠 Found {count} new listing(s)!",
        "check_failed": "❌ Check failed:\n{error}",
        "check_omitted": "… and {remaining} more new listing(s) omitted (limit: {limit}).",
        "type_house": "House",
        "type_apartment": "Apartment",
        "radius_exact": "Exact city (0 km)",
        "status_title": "Monitoring status",
        "status_health": "Funda status",
        "status_ok": "OK",
        "status_error": "Error",
        "status_pending": "Not yet polled",
        "status_last_success": "Last successful poll",
        "status_next_run": "Next scheduled poll",
        "status_results": "Last result count",
        "status_failures": "Consecutive failures",
        "status_last_error": "Last error",
    },
    "nl": {
        "welcome": "Welkom bij de Funda koopbot.",
        "choose_language": "Kies je taal:",
        "language_saved": "Taal ingesteld op Nederlands.",
        "filters_intro": "Stel hieronder je Funda-zoekopdracht in. Je kunt de knoppen of commando's gebruiken.",
        "location": "Locatie", "price": "Prijs", "area": "Woonoppervlak", "rooms": "Kamers",
        "bedrooms": "Slaapkamers", "year": "Bouwjaar", "type": "Woningtype",
        "energy": "Energielabel", "radius": "Straal", "publication": "Aangeboden sinds", "language": "Taal",
        "start_monitoring": "Monitoring starten", "stop_monitoring": "Monitoring stoppen",
        "filters": "Mijn filters", "clear": "Filters wissen", "all_locations": "alle locaties",
        "all_types": "alle woningtypen", "all_labels": "alle labels", "no_limit": "geen limiet",
        "all_posted": "elke leeftijd", "monitoring": "Monitoring", "on": "aan", "off": "uit", "none": "geen",
        "back": "Terug", "save": "Opslaan", "cancel": "Annuleren", "done": "Klaar", "change_language": "Taal wijzigen",
        "enter_range": "Voer MIN MAX in (bijv. 300k 500k of 0 voor geen limiet). Bijvoorbeeld: {example}",
        "enter_location": "Voer één of meer steden in, gescheiden met +. Bijvoorbeeld: Rotterdam+Utrecht",
        "enter_type": "Selecteer woningtypen hieronder, of typ ze met + (bijv. house+apartment):",
        "enter_energy": "Selecteer energielabels hieronder, of typ ze met + (bijv. A+B+C):",
        "enter_radius": "Kies zoekstraal in km:",
        "enter_publication": "Kies aangeboden sinds:",
        "invalid": "Deze waarde is niet geldig. Probeer opnieuw.",
        "range_usage": "Gebruik /{label} MIN MAX",
        "saved": "Filter bijgewerkt.",
        "cancelled": "Geannuleerd.",
        "confirm_clear_prompt": "Weet je zeker dat je alle filters wilt wissen?",
        "confirm_clear_yes": "Ja, wis alles",
        "monitor_started": "Monitoring gestart.",
        "monitor_stopped": "Monitoring gestopt.",
        "nothing_to_clear": "Filters gewist.",
        "help": "Gebruik de knoppen om je zoekopdracht in te stellen. Commando's zijn hieronder beschikbaar:",
        "link": "Funda zoeklink:",
        "language_first": "Kies eerst een taal.",
        "status_button": "Status",
        "link_button": "Funda link",
        "check_button": "Nu checken",
        "checking": "🔄 Funda controleren op nieuwe woningen…",
        "check_none": "✅ Geen nieuwe woningen gevonden voor je huidige filters.",
        "check_found": "🏠 {count} nieuwe woning(en) gevonden!",
        "check_failed": "❌ Controle mislukt:\n{error}",
        "check_omitted": "… en nog {remaining} nieuwe woning(en) niet getoond (limiet: {limit}).",
        "type_house": "Woonhuis",
        "type_apartment": "Appartement",
        "radius_exact": "Exacte stad (0 km)",
        "status_title": "Monitoringstatus",
        "status_health": "Funda-status",
        "status_ok": "OK",
        "status_error": "Fout",
        "status_pending": "Nog niet gecontroleerd",
        "status_last_success": "Laatste geslaagde check",
        "status_next_run": "Volgende geplande check",
        "status_results": "Laatste aantal woningen",
        "status_failures": "Opeenvolgende fouten",
        "status_last_error": "Laatste fout",
    },
}


def default_search(chat_id, language=""):
    return {
        "chat_id": str(chat_id), "language": language,
        "min_price": 0, "max_price": 0, "min_sqm": 0, "max_sqm": 0,
        "min_rooms": 0, "max_rooms": 0, "min_bedrooms": 0, "max_bedrooms": 0,
        "min_year": 0, "max_year": 0, "radius_km": 0, "publication_days": 0,
        "cities": [], "object_types": [], "energy_labels": [], "active": False,
    }


def _db_path(context: ContextTypes.DEFAULT_TYPE) -> str:
    return context.bot_data["cfg"].DB_PATH


def get_search(db_path: str, chat_id):
    return db.get_search(db_path, str(chat_id)) or default_search(chat_id)


def lang(search):
    return search.get("language") if search.get("language") in TEXT else ""


def t(search, key, **kwargs):
    language = lang(search) or "en"
    return TEXT[language][key].format(**kwargs)


def language_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🇳🇱 Nederlands", callback_data="language_nl"),
         InlineKeyboardButton("🇬🇧 English", callback_data="language_en")]
    ])


def cancel_keyboard(s):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"❌ {t(s, 'cancel')}", callback_data="cancel_action")],
    ])


def clear_confirm_keyboard(s):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(f"🧹 {t(s, 'confirm_clear_yes')}", callback_data="confirm_clear"),
            InlineKeyboardButton(f"❌ {t(s, 'cancel')}", callback_data="cancel_action"),
        ]
    ])


def radius_keyboard(s):
    current = int(s.get("radius_km") or 0)
    rows = []
    pair = []
    for km in RADIUS_OPTIONS:
        label = t(s, "radius_exact") if km == 0 else f"{km} km"
        prefix = "✅ " if current == km else ""
        pair.append(InlineKeyboardButton(f"{prefix}{label}", callback_data=f"radius_{km}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([InlineKeyboardButton(f"❌ {t(s, 'cancel')}", callback_data="cancel_action")])
    return InlineKeyboardMarkup(rows)


def type_keyboard(s):
    selected = {x.lower() for x in s.get("object_types", [])}
    rows = [
        [
            InlineKeyboardButton(
                f"{'✅ ' if 'house' in selected else '🏡 '}{t(s, 'type_house')}",
                callback_data="type_toggle_house",
            ),
            InlineKeyboardButton(
                f"{'✅ ' if 'apartment' in selected else '🏢 '}{t(s, 'type_apartment')}",
                callback_data="type_toggle_apartment",
            ),
        ],
        [InlineKeyboardButton(f"✔️ {t(s, 'done')}", callback_data="picker_done")],
    ]
    return InlineKeyboardMarkup(rows)


def energy_keyboard(s):
    selected = {x.upper() for x in s.get("energy_labels", [])}
    rows = []
    row = []
    for label in ENERGY_LABEL_OPTIONS:
        prefix = "✅ " if label in selected else ""
        row.append(InlineKeyboardButton(f"{prefix}{label}", callback_data=f"energy_toggle_{label}"))
        if len(row) == 4:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(f"✔️ {t(s, 'done')}", callback_data="picker_done")])
    return InlineKeyboardMarkup(rows)


def publication_keyboard(s):
    language = lang(s) or "en"
    current = int(s.get("publication_days") or 0)
    labels = {
        0: "Any age" if language == "en" else "Alle",
        1: "Today" if language == "en" else "Vandaag",
        3: "3 days" if language == "en" else "3 dagen",
        5: "5 days" if language == "en" else "5 dagen",
        10: "10 days" if language == "en" else "10 dagen",
        30: "30 days" if language == "en" else "30 dagen",
    }
    rows = []
    pair = []
    for days in PUBLICATION_OPTIONS:
        prefix = "✅ " if current == days else ""
        pair.append(InlineKeyboardButton(f"{prefix}{labels[days]}", callback_data=f"publication_{days}"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([InlineKeyboardButton(f"❌ {t(s, 'cancel')}", callback_data="cancel_action")])
    return InlineKeyboardMarkup(rows)


def main_keyboard(s):
    buttons = [
        [InlineKeyboardButton(f"📍 {t(s, 'location')}", callback_data="edit_city"), InlineKeyboardButton(f"💰 {t(s, 'price')}", callback_data="edit_price")],
        [InlineKeyboardButton(f"📐 {t(s, 'area')}", callback_data="edit_sqm"), InlineKeyboardButton(f"🚪 {t(s, 'rooms')}", callback_data="edit_rooms")],
        [InlineKeyboardButton(f"🛏 {t(s, 'bedrooms')}", callback_data="edit_bedrooms"), InlineKeyboardButton(f"🏗 {t(s, 'year')}", callback_data="edit_year")],
        [InlineKeyboardButton(f"🏡 {t(s, 'type')}", callback_data="edit_type"), InlineKeyboardButton(f"⚡ {t(s, 'energy')}", callback_data="edit_energy")],
        [InlineKeyboardButton(f"📏 {t(s, 'radius')}", callback_data="edit_radius"), InlineKeyboardButton(f"🕒 {t(s, 'publication')}", callback_data="edit_publication")],
        [InlineKeyboardButton(f"⚙️ {t(s, 'filters')}", callback_data="show_filters"), InlineKeyboardButton(f"🧹 {t(s, 'clear')}", callback_data="clear")],
        [
            InlineKeyboardButton(f"🔄 {t(s, 'check_button')}", callback_data="check_now"),
            InlineKeyboardButton(f"📊 {t(s, 'status_button')}", callback_data="show_status"),
            InlineKeyboardButton(f"🔗 {t(s, 'link_button')}", callback_data="show_link"),
        ],
        [InlineKeyboardButton(f"🌐 {t(s, 'change_language')}", callback_data="choose_language")],
        [
            InlineKeyboardButton(
                f"{'⏸' if s['active'] else '▶️'} {t(s, 'stop_monitoring') if s['active'] else t(s, 'start_monitoring')}",
                callback_data="toggle_monitoring",
            )
        ],
    ]
    return InlineKeyboardMarkup(buttons)


def fmt(v, suffix="", language="en"):
    if not v:
        return TEXT[language]["none"]
    return f"{v}{suffix}"


def publication_label(value, language):
    labels = {
        0: TEXT[language]["all_posted"],
        1: "today" if language == "en" else "vandaag",
        3: "3 days" if language == "en" else "3 dagen",
        5: "5 days" if language == "en" else "5 dagen",
        10: "10 days" if language == "en" else "10 dagen",
        30: "30 days" if language == "en" else "30 dagen",
    }
    return labels.get(int(value or 0), TEXT[language]["none"])


def summary(s):
    language = lang(s) or "en"
    locations = html.escape(", ".join(s["cities"])) if s["cities"] else TEXT[language]["all_locations"]
    types = html.escape(", ".join(s["object_types"])) if s["object_types"] else TEXT[language]["all_types"]
    labels = html.escape(", ".join(s["energy_labels"])) if s["energy_labels"] else TEXT[language]["all_labels"]
    price = f"€{s['min_price']:,} – €{s['max_price']:,}".replace(",", ".") if s["min_price"] or s["max_price"] else TEXT[language]["no_limit"]
    return (
        f"🏠 <b>Funda {'property search' if language == 'en' else 'koop zoeken'}</b>\n\n"
        f"📍 {TEXT[language]['location']}: {locations}\n"
        f"📏 {TEXT[language]['radius']}: {fmt(s['radius_km'], ' km', language)}\n"
        f"💰 {TEXT[language]['price']}: {price}\n"
        f"📐 {TEXT[language]['area']}: {fmt(s['min_sqm'], ' m²', language)} – {fmt(s['max_sqm'], ' m²', language)}\n"
        f"🚪 {TEXT[language]['rooms']}: {fmt(s['min_rooms'], '', language)} – {fmt(s['max_rooms'], '', language)}\n"
        f"🛏 {TEXT[language]['bedrooms']}: {fmt(s['min_bedrooms'], '', language)} – {fmt(s['max_bedrooms'], '', language)}\n"
        f"🏗 {TEXT[language]['year']}: {fmt(s['min_year'], '', language)} – {fmt(s['max_year'], '', language)}\n"
        f"🏡 {TEXT[language]['type']}: {types}\n"
        f"⚡ {TEXT[language]['energy']}: {labels}\n"
        f"🕒 {TEXT[language]['publication']}: {publication_label(s.get('publication_days'), language)}\n"
        f"▶️ {TEXT[language]['monitoring']}: {TEXT[language]['on'] if s['active'] else TEXT[language]['off']}"
    )


def _fmt_timestamp(value, language: str) -> str:
    if not value:
        return TEXT[language]["none"]
    return value.strftime("%Y-%m-%d %H:%M:%S UTC")


def status_summary(s: dict, status: dict) -> str:
    language = lang(s) or "en"
    funda_ok = status.get("funda_ok")
    if funda_ok is True:
        health = f"✅ {TEXT[language]['status_ok']}"
    elif funda_ok is False:
        health = f"⚠️ {TEXT[language]['status_error']}"
    else:
        health = f"⏳ {TEXT[language]['status_pending']}"

    result_count = status.get("result_count")
    results_text = str(result_count) if result_count is not None else TEXT[language]["none"]

    lines = [
        f"📊 <b>{TEXT[language]['status_title']}</b>",
        "",
        f"▶️ {TEXT[language]['monitoring']}: {TEXT[language]['on'] if s['active'] else TEXT[language]['off']}",
        f"🔎 {TEXT[language]['status_health']}: {health}",
        f"🕒 {TEXT[language]['status_last_success']}: {_fmt_timestamp(status.get('last_success'), language)}",
        f"⏭ {TEXT[language]['status_next_run']}: {_fmt_timestamp(status.get('next_run'), language)}",
        f"🏠 {TEXT[language]['status_results']}: {results_text}",
    ]
    if status.get("failures"):
        lines.append(f"🔁 {TEXT[language]['status_failures']}: {status['failures']}")
    if status.get("last_error"):
        lines.append(f"❌ {TEXT[language]['status_last_error']}: {html.escape(str(status['last_error'])[:300])}")
    return "\n".join(lines)


def require_language(update, context):
    s = get_search(_db_path(context), update.effective_chat.id)
    return s if lang(s) else None


async def show_language(message):
    await message.reply_text("Please choose your language / Kies je taal:", reply_markup=language_keyboard())


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = get_search(_db_path(context), update.effective_chat.id)
    if not lang(s):
        await update.message.reply_text("Welcome / Welkom!\n\nPlease choose your language / Kies je taal:", reply_markup=language_keyboard())
        return
    await update.message.reply_text(
        f"{t(s, 'welcome')}\n\n{t(s, 'filters_intro')}",
        reply_markup=main_keyboard(s),
    )


async def filters_command(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    await update.message.reply_text(summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))


async def status_command(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    status = runtime_status.get(update.effective_chat.id)
    await update.message.reply_text(status_summary(s, status), parse_mode="HTML", reply_markup=main_keyboard(s))


async def help_command(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    await update.message.reply_text(
        t(s, "help")
        + "\n\n/city Rotterdam+Utrecht\n/price 300k 500k\n/sqm 80 150\n/rooms 3 6\n/bedrooms 2 4"
        + "\n/year 1990 2026\n/type house+apartment\n/energy A+B+C\n/radius 10\n/posted 3"
        + "\n/check\n/status\n/clear\n/on\n/off\n/link\n/test\n/diagnose"
    )


async def _run_check_for_chat(message, cfg, chat_id: str, s: dict) -> None:
    language = lang(s) or "en"
    await message.reply_text(t(s, "checking"))

    if cfg.TEST_MODE:
        listings = [
            test_data.listing_for_notification(item)
            for item in test_data.TEST_LISTINGS
            if test_data.matches_search(item, s)
        ]
    else:
        try:
            known_urls = db.get_seen_urls_for_search(cfg.DB_PATH, chat_id)
            listings = await asyncio.to_thread(funda.search, s, cfg.MAX_SEARCH_PAGES, known_urls)
            next_run = datetime.now(UTC) + timedelta(seconds=cfg.POLL_INTERVAL_SECONDS)
            runtime_status.mark_success(chat_id, next_run, len(listings))
        except Exception as exc:
            await message.reply_text(t(s, "check_failed", error=str(exc)[:400]), reply_markup=main_keyboard(s))
            return

    new_listings = []
    for listing in listings:
        if db.is_new_for_search(cfg.DB_PATH, chat_id, listing["url"]):
            db.mark_search_seen(cfg.DB_PATH, chat_id, listing["url"])
            if db.is_new(cfg.DB_PATH, listing["url"]):
                db.mark_seen(cfg.DB_PATH, listing)
            new_listings.append(listing)

    if not new_listings:
        await message.reply_text(t(s, "check_none"), reply_markup=main_keyboard(s))
        return

    await message.reply_text(t(s, "check_found", count=len(new_listings)))
    open_label = notifier.OPEN_BUTTON.get(language, notifier.OPEN_BUTTON["en"])
    shown = new_listings[:MAX_CHECK_MESSAGES]
    for index, listing in enumerate(shown):
        text = notifier.format_listing(listing, language=language, include_header=False)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(open_label, url=listing["url"])]])
        await message.reply_text(text, disable_web_page_preview=False, reply_markup=kb)
        if index + 1 < len(shown):
            await asyncio.sleep(CHECK_MESSAGE_DELAY)

    remaining = len(new_listings) - len(shown)
    if remaining > 0:
        await message.reply_text(t(s, "check_omitted", remaining=remaining, limit=MAX_CHECK_MESSAGES))


async def check_command(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    await _run_check_for_chat(update.message, context.bot_data["cfg"], str(update.effective_chat.id), s)


def parse_number(raw: str) -> int:
    cleaned = raw.strip().lower().replace("€", "").replace(" ", "")
    if not cleaned:
        raise ValueError("empty number")
    if cleaned.endswith("k"):
        num_str = cleaned[:-1].replace(",", ".")
        value = float(num_str)
        if value < 0:
            raise ValueError("negative")
        return round(value * 1000)
    # Strip Dutch thousands separators like 300.000
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", cleaned):
        cleaned = cleaned.replace(".", "")
    value = int(cleaned)
    if value < 0:
        raise ValueError("negative")
    return value


def parse_range(args, label, s):
    if len(args) != 2:
        raise ValueError(t(s, "range_usage", label=label))
    a, b = parse_number(args[0]), parse_number(args[1])
    if a < 0 or b < 0 or (b and a > b):
        raise ValueError(t(s, "invalid"))
    return a, b


async def save_range(update, context, key_min, key_max, label):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    try:
        a, b = parse_range(context.args, label, s)
    except (ValueError, TypeError):
        await update.message.reply_text(t(s, "invalid")); return
    s[key_min], s[key_max] = a, b
    db.save_search(_db_path(context), update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def price(update, context): await save_range(update, context, "min_price", "max_price", "price")
async def sqm(update, context): await save_range(update, context, "min_sqm", "max_sqm", "sqm")
async def rooms(update, context): await save_range(update, context, "min_rooms", "max_rooms", "rooms")
async def bedrooms(update, context): await save_range(update, context, "min_bedrooms", "max_bedrooms", "bedrooms")
async def year(update, context): await save_range(update, context, "min_year", "max_year", "year")


async def city(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    s["cities"] = [x.strip().lower() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(_db_path(context), update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def type_command(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    s["object_types"] = [x.strip().lower() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(_db_path(context), update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def energy(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    s["energy_labels"] = [x.strip().upper() for x in " ".join(context.args).replace(",", "+").split("+") if x.strip()]
    db.save_search(_db_path(context), update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def radius(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    try:
        value = int(context.args[0])
        if value not in RADIUS_OPTIONS: raise ValueError
    except (ValueError, IndexError):
        await update.message.reply_text(t(s, "invalid")); return
    s["radius_km"] = value
    db.save_search(_db_path(context), update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def posted(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    try:
        value = int(context.args[0])
        if value not in PUBLICATION_OPTIONS: raise ValueError
    except (ValueError, IndexError):
        await update.message.reply_text(t(s, "invalid")); return
    s["publication_days"] = value
    db.save_search(_db_path(context), update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved"), reply_markup=main_keyboard(s))


async def clear(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    new_search = default_search(update.effective_chat.id, s["language"])
    db.save_search(_db_path(context), update.effective_chat.id, new_search)
    await update.message.reply_text(t(new_search, "nothing_to_clear"), reply_markup=main_keyboard(new_search))


async def set_monitoring(update, context, active):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    s["active"] = active
    db.save_search(_db_path(context), update.effective_chat.id, s)
    await update.message.reply_text(t(s, "monitor_started" if active else "monitor_stopped"), reply_markup=main_keyboard(s))


async def on(update, context): await set_monitoring(update, context, True)
async def off(update, context): await set_monitoring(update, context, False)


async def link(update, context):
    s = require_language(update, context)
    if not s:
        await show_language(update.message); return
    try:
        funda_link = build_funda_link(s)
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return
    await update.message.reply_text(t(s, "link") + "\n" + funda_link, disable_web_page_preview=True)


async def language_command(update, context):
    await show_language(update.message)


def pending_prompt(s, action):
    language = lang(s) or "en"
    prompts = {
        "city": TEXT[language]["enter_location"],
        "price": TEXT[language]["enter_range"].format(example="300k 500k"),
        "sqm": TEXT[language]["enter_range"].format(example="80 150"),
        "rooms": TEXT[language]["enter_range"].format(example="3 6"),
        "bedrooms": TEXT[language]["enter_range"].format(example="2 4"),
        "year": TEXT[language]["enter_range"].format(example="1990 2026"),
        "type": TEXT[language]["enter_type"],
        "energy": TEXT[language]["enter_energy"],
        "radius": TEXT[language]["enter_radius"],
        "publication": TEXT[language]["enter_publication"],
    }
    return prompts[action]


async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    chat_id = q.message.chat.id
    db_path = _db_path(context)

    if q.data in ("language_nl", "language_en"):
        selected = q.data.split("_", 1)[1]
        s = get_search(db_path, chat_id)
        s["language"] = selected
        db.save_search(db_path, chat_id, s)
        await q.edit_message_text(
            TEXT[selected]["language_saved"] + "\n\n" + TEXT[selected]["filters_intro"] + "\n\n" + summary(s),
            parse_mode="HTML",
            reply_markup=main_keyboard(s),
        )
        return

    s = get_search(db_path, chat_id)
    if not lang(s):
        await show_language(q.message)
        return

    if q.data == "choose_language":
        await show_language(q.message)
        return
    if q.data == "cancel_action":
        context.user_data.pop("pending_filter", None)
        await q.edit_message_text(t(s, "cancelled") + "\n\n" + summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))
        return
    if q.data == "picker_done":
        context.user_data.pop("pending_filter", None)
        await q.edit_message_text(summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))
        return
    if q.data == "show_filters":
        await q.message.reply_text(summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))
        return
    if q.data == "show_status":
        status = runtime_status.get(chat_id)
        await q.message.reply_text(status_summary(s, status), parse_mode="HTML", reply_markup=main_keyboard(s))
        return
    if q.data == "show_link":
        try:
            funda_link = build_funda_link(s)
        except ValueError as exc:
            await q.message.reply_text(str(exc))
            return
        await q.message.reply_text(t(s, "link") + "\n" + funda_link, disable_web_page_preview=True)
        return
    if q.data == "check_now":
        await _run_check_for_chat(q.message, context.bot_data["cfg"], str(chat_id), s)
        return
    if q.data == "toggle_monitoring":
        s["active"] = not s["active"]
        db.save_search(db_path, chat_id, s)
        await q.edit_message_text(summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))
        return
    if q.data == "clear":
        await q.edit_message_text(t(s, "confirm_clear_prompt"), reply_markup=clear_confirm_keyboard(s))
        return
    if q.data == "confirm_clear":
        context.user_data.pop("pending_filter", None)
        s = default_search(chat_id, s["language"])
        db.save_search(db_path, chat_id, s)
        await q.edit_message_text(t(s, "nothing_to_clear") + "\n\n" + summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))
        return
    if q.data.startswith("publication_"):
        try:
            publication_value = int(q.data.split("_", 1)[1])
            if publication_value not in PUBLICATION_OPTIONS:
                raise ValueError
        except ValueError:
            await q.message.reply_text(t(s, "invalid"))
            return
        context.user_data.pop("pending_filter", None)
        s["publication_days"] = publication_value
        db.save_search(db_path, chat_id, s)
        await q.edit_message_text(summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))
        return
    if q.data.startswith("radius_"):
        try:
            radius_value = int(q.data.split("_", 1)[1])
            if radius_value not in RADIUS_OPTIONS:
                raise ValueError
        except ValueError:
            await q.message.reply_text(t(s, "invalid"))
            return
        context.user_data.pop("pending_filter", None)
        s["radius_km"] = radius_value
        db.save_search(db_path, chat_id, s)
        await q.edit_message_text(summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))
        return
    if q.data.startswith("type_toggle_"):
        chosen = q.data.split("type_toggle_", 1)[1].lower()
        if chosen in PROPERTY_TYPE_OPTIONS:
            current = [x.lower() for x in s.get("object_types", [])]
            if chosen in current:
                current.remove(chosen)
            else:
                current.append(chosen)
            s["object_types"] = current
            db.save_search(db_path, chat_id, s)
            await q.edit_message_reply_markup(reply_markup=type_keyboard(s))
        return
    if q.data.startswith("energy_toggle_"):
        chosen = q.data.split("energy_toggle_", 1)[1].upper()
        if chosen in ENERGY_LABEL_OPTIONS:
            current = [x.upper() for x in s.get("energy_labels", [])]
            if chosen in current:
                current.remove(chosen)
            else:
                current.append(chosen)
            s["energy_labels"] = current
            db.save_search(db_path, chat_id, s)
            await q.edit_message_reply_markup(reply_markup=energy_keyboard(s))
        return

    action_map = {
        "edit_city": "city", "edit_price": "price", "edit_sqm": "sqm", "edit_rooms": "rooms",
        "edit_bedrooms": "bedrooms", "edit_year": "year", "edit_type": "type", "edit_energy": "energy",
        "edit_radius": "radius", "edit_publication": "publication",
    }
    action = action_map.get(q.data)
    if action:
        context.user_data["pending_filter"] = action
        if action == "publication":
            await q.message.reply_text(t(s, "enter_publication"), reply_markup=publication_keyboard(s))
            return
        if action == "radius":
            await q.message.reply_text(t(s, "enter_radius"), reply_markup=radius_keyboard(s))
            return
        if action == "type":
            await q.message.reply_text(t(s, "enter_type"), reply_markup=type_keyboard(s))
            return
        if action == "energy":
            await q.message.reply_text(t(s, "enter_energy"), reply_markup=energy_keyboard(s))
            return
        await q.message.reply_text(pending_prompt(s, action), reply_markup=cancel_keyboard(s))


async def text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    s = require_language(update, context)
    if not s:
        await show_language(update.message)
        return
    action = context.user_data.pop("pending_filter", None)
    if not action:
        await update.message.reply_text(t(s, "help"), reply_markup=main_keyboard(s))
        return

    value = update.message.text.strip()
    try:
        if action == "city":
            s["cities"] = [x.strip().lower() for x in value.replace(",", "+").split("+") if x.strip()]
        elif action == "type":
            s["object_types"] = [x.strip().lower() for x in value.replace(",", "+").split("+") if x.strip()]
        elif action == "energy":
            s["energy_labels"] = [x.strip().upper() for x in value.replace(",", "+").split("+") if x.strip()]
        elif action == "radius":
            radius_value = int(value)
            if radius_value not in RADIUS_OPTIONS: raise ValueError
            s["radius_km"] = radius_value
        elif action == "publication":
            publication_value = int(value)
            if publication_value not in PUBLICATION_OPTIONS: raise ValueError
            s["publication_days"] = publication_value
        else:
            parts = value.replace(",", " ").split()
            a, b = parse_range(parts, action, s)
            keys = {
                "price": ("min_price", "max_price"), "sqm": ("min_sqm", "max_sqm"),
                "rooms": ("min_rooms", "max_rooms"), "bedrooms": ("min_bedrooms", "max_bedrooms"),
                "year": ("min_year", "max_year"),
            }
            s[keys[action][0]], s[keys[action][1]] = a, b
    except (ValueError, TypeError):
        context.user_data["pending_filter"] = action
        await update.message.reply_text(
            t(s, "invalid") + "\n\n" + pending_prompt(s, action),
            reply_markup=cancel_keyboard(s),
        )
        return

    db.save_search(_db_path(context), update.effective_chat.id, s)
    await update.message.reply_text(t(s, "saved") + "\n\n" + summary(s), parse_mode="HTML", reply_markup=main_keyboard(s))


async def enforce_allowlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cfg = context.bot_data["cfg"]
    chat = update.effective_chat
    if chat is None or cfg.is_chat_allowed(chat.id):
        return
    logger.warning("Blocked unauthorized Telegram chat %s", chat.id)
    if update.callback_query:
        await update.callback_query.answer("Unauthorized.", show_alert=True)
    raise ApplicationHandlerStop


async def _register_commands(application: Application) -> None:
    try:
        await application.bot.set_my_commands(BOT_COMMANDS)
    except Exception as exc:
        logger.warning("Could not register Telegram bot commands: %s", exc)


def build_application(cfg):
    app = Application.builder().token(cfg.TELEGRAM_BOT_TOKEN).post_init(_register_commands).build()
    app.bot_data["cfg"] = cfg
    app.add_handler(TypeHandler(Update, enforce_allowlist), group=-1)
    handlers = {
        "start": start, "help": help_command, "filters": filters_command, "status": status_command,
        "check": check_command, "language": language_command, "price": price, "sqm": sqm, "rooms": rooms,
        "bedrooms": bedrooms, "year": year, "city": city, "type": type_command, "energy": energy,
        "radius": radius, "posted": posted, "clear": clear, "on": on, "off": off, "link": link,
    }
    for command, handler in handlers.items():
        app.add_handler(CommandHandler(command, handler))
    app.add_handler(CallbackQueryHandler(button))
    app.add_handler(MessageHandler(tg_filters.TEXT & ~tg_filters.COMMAND, text_input))
    return app
