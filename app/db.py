import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SEARCH_COLUMNS = {
    "language": "TEXT NOT NULL DEFAULT ''",
    "min_price": "INTEGER NOT NULL DEFAULT 0", "max_price": "INTEGER NOT NULL DEFAULT 0",
    "min_sqm": "INTEGER NOT NULL DEFAULT 0", "max_sqm": "INTEGER NOT NULL DEFAULT 0",
    "min_rooms": "INTEGER NOT NULL DEFAULT 0", "max_rooms": "INTEGER NOT NULL DEFAULT 0",
    "min_bedrooms": "INTEGER NOT NULL DEFAULT 0", "max_bedrooms": "INTEGER NOT NULL DEFAULT 0",
    "min_year": "INTEGER NOT NULL DEFAULT 0", "max_year": "INTEGER NOT NULL DEFAULT 0",
    "radius_km": "INTEGER NOT NULL DEFAULT 0", "cities": "TEXT NOT NULL DEFAULT ''",
    "object_types": "TEXT NOT NULL DEFAULT ''", "energy_labels": "TEXT NOT NULL DEFAULT ''",
    "publication_days": "INTEGER NOT NULL DEFAULT 0",
    "active": "INTEGER NOT NULL DEFAULT 1", "updated_at": "TEXT NOT NULL DEFAULT ''",
}


def init(db_path: str) -> None:
    if db_path != ":memory:":
        parent = os.path.dirname(db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
    with _connect(db_path) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("""CREATE TABLE IF NOT EXISTS seen_listings (
            url TEXT PRIMARY KEY, address TEXT, city TEXT, price INTEGER, sqm INTEGER, first_seen TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS search_seen (
            chat_id TEXT NOT NULL, url TEXT NOT NULL, seen_at TEXT NOT NULL,
            PRIMARY KEY (chat_id, url))""")
        con.execute("""CREATE TABLE IF NOT EXISTS searches (
            chat_id TEXT PRIMARY KEY, min_price INTEGER NOT NULL DEFAULT 0,
            max_price INTEGER NOT NULL DEFAULT 0, min_sqm INTEGER NOT NULL DEFAULT 0,
            cities TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL DEFAULT '')""")
        existing = {row[1] for row in con.execute("PRAGMA table_info(searches)")}
        for name, definition in SEARCH_COLUMNS.items():
            if name not in existing:
                con.execute(f"ALTER TABLE searches ADD COLUMN {name} {definition}")


def is_seeded(db_path: str) -> bool:
    with _connect(db_path) as con:
        return con.execute("SELECT 1 FROM seen_listings LIMIT 1").fetchone() is not None


def is_search_seeded(db_path: str, chat_id: str) -> bool:
    with _connect(db_path) as con:
        return con.execute("SELECT 1 FROM search_seen WHERE chat_id = ? LIMIT 1", (str(chat_id),)).fetchone() is not None


def is_new(db_path: str, url: str) -> bool:
    with _connect(db_path) as con:
        return con.execute("SELECT 1 FROM seen_listings WHERE url = ?", (url,)).fetchone() is None


def mark_seen(db_path: str, listing: dict) -> None:
    with _connect(db_path) as con:
        con.execute("""INSERT OR IGNORE INTO seen_listings
            (url, address, city, price, sqm, first_seen) VALUES (?, ?, ?, ?, ?, ?)""",
            (listing["url"], listing["address"], listing["city"], listing["price"], listing["sqm"],
             datetime.now(timezone.utc).isoformat()))


def is_new_for_search(db_path: str, chat_id: str, url: str) -> bool:
    with _connect(db_path) as con:
        return con.execute("SELECT 1 FROM search_seen WHERE chat_id=? AND url=?", (str(chat_id), url)).fetchone() is None


def get_seen_urls_for_search(db_path: str, chat_id: str) -> set[str]:
    with _connect(db_path) as con:
        rows = con.execute("SELECT url FROM search_seen WHERE chat_id=?", (str(chat_id),)).fetchall()
    return {row[0] for row in rows}


def mark_search_seen(db_path: str, chat_id: str, url: str) -> None:
    with _connect(db_path) as con:
        con.execute("INSERT OR IGNORE INTO search_seen (chat_id,url,seen_at) VALUES (?,?,?)",
                    (str(chat_id), url, datetime.now(timezone.utc).isoformat()))


def get_search(db_path: str, chat_id: str):
    with _connect(db_path) as con:
        row = con.execute("""SELECT chat_id, language, min_price, max_price, min_sqm, max_sqm,
            min_rooms, max_rooms, min_bedrooms, max_bedrooms, min_year, max_year,
            radius_km, cities, object_types, energy_labels, publication_days, active
            FROM searches WHERE chat_id = ?""", (str(chat_id),)).fetchone()
    return _row_to_search(row) if row else None


def save_search(db_path: str, chat_id: str, search: dict) -> None:
    now = datetime.now(timezone.utc).isoformat()
    values = (str(chat_id), search.get("language", ""), search.get("min_price", 0), search.get("max_price", 0),
              search.get("min_sqm", 0), search.get("max_sqm", 0), search.get("min_rooms", 0), search.get("max_rooms", 0),
              search.get("min_bedrooms", 0), search.get("max_bedrooms", 0), search.get("min_year", 0),
              search.get("max_year", 0), search.get("radius_km", 0), ",".join(_clean(search.get("cities", []))),
              ",".join(_clean(search.get("object_types", []))), ",".join(_clean(search.get("energy_labels", []))),
              int(search.get("publication_days", 0) or 0), int(bool(search.get("active", True))), now)
    with _connect(db_path) as con:
        con.execute("""INSERT INTO searches
            (chat_id,language,min_price,max_price,min_sqm,max_sqm,min_rooms,max_rooms,min_bedrooms,max_bedrooms,
             min_year,max_year,radius_km,cities,object_types,energy_labels,publication_days,active,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(chat_id) DO UPDATE SET
             language=excluded.language,min_price=excluded.min_price,max_price=excluded.max_price,
             min_sqm=excluded.min_sqm,max_sqm=excluded.max_sqm,min_rooms=excluded.min_rooms,max_rooms=excluded.max_rooms,
             min_bedrooms=excluded.min_bedrooms,max_bedrooms=excluded.max_bedrooms,min_year=excluded.min_year,max_year=excluded.max_year,
             radius_km=excluded.radius_km,cities=excluded.cities,object_types=excluded.object_types,
             energy_labels=excluded.energy_labels,publication_days=excluded.publication_days,active=excluded.active,updated_at=excluded.updated_at""", values)


def get_active_searches(db_path: str) -> list[dict]:
    with _connect(db_path) as con:
        rows = con.execute("""SELECT chat_id,language,min_price,max_price,min_sqm,max_sqm,min_rooms,max_rooms,
            min_bedrooms,max_bedrooms,min_year,max_year,radius_km,cities,object_types,energy_labels,publication_days,active
            FROM searches WHERE active=1""").fetchall()
    return [_row_to_search(row) for row in rows]


def _row_to_search(row):
    return {"chat_id": row[0], "language": row[1], "min_price": row[2], "max_price": row[3], "min_sqm": row[4], "max_sqm": row[5],
            "min_rooms": row[6], "max_rooms": row[7], "min_bedrooms": row[8], "max_bedrooms": row[9],
            "min_year": row[10], "max_year": row[11], "radius_km": row[12], "cities": _split(row[13]),
            "object_types": _split(row[14]), "energy_labels": _split(row[15]), "publication_days": row[16], "active": bool(row[17])}


def _split(value):
    return [x for x in value.split(",") if x]


def _clean(values):
    return [str(x).strip().lower() for x in values if str(x).strip()]


@contextmanager
def _connect(db_path: str):
    con = sqlite3.connect(db_path, timeout=30.0)
    con.execute("PRAGMA busy_timeout=5000")
    try:
        yield con
        con.commit()
    finally:
        con.close()
