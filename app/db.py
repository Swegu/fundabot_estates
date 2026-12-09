from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime

SCHEMA_VERSION = 2

SEARCH_COLUMNS = {
    "name": "TEXT NOT NULL DEFAULT 'Default'",
    "min_price": "INTEGER NOT NULL DEFAULT 0",
    "max_price": "INTEGER NOT NULL DEFAULT 0",
    "min_sqm": "INTEGER NOT NULL DEFAULT 0",
    "max_sqm": "INTEGER NOT NULL DEFAULT 0",
    "min_rooms": "INTEGER NOT NULL DEFAULT 0",
    "max_rooms": "INTEGER NOT NULL DEFAULT 0",
    "min_bedrooms": "INTEGER NOT NULL DEFAULT 0",
    "max_bedrooms": "INTEGER NOT NULL DEFAULT 0",
    "min_year": "INTEGER NOT NULL DEFAULT 0",
    "max_year": "INTEGER NOT NULL DEFAULT 0",
    "radius_km": "INTEGER NOT NULL DEFAULT 0",
    "cities": "TEXT NOT NULL DEFAULT ''",
    "object_types": "TEXT NOT NULL DEFAULT ''",
    "energy_labels": "TEXT NOT NULL DEFAULT ''",
    "publication_days": "INTEGER NOT NULL DEFAULT 0",
    "delivery_mode": "TEXT NOT NULL DEFAULT 'instant'",
    "active": "INTEGER NOT NULL DEFAULT 1",
    "created_at": "TEXT NOT NULL DEFAULT ''",
    "updated_at": "TEXT NOT NULL DEFAULT ''",
}

LISTING_EXTRA_COLUMNS = {
    "postcode": "TEXT NOT NULL DEFAULT ''",
    "neighborhood": "TEXT NOT NULL DEFAULT ''",
    "rooms": "INTEGER",
    "bedrooms": "INTEGER",
    "energy_label": "TEXT NOT NULL DEFAULT ''",
    "year": "INTEGER",
    "photo_url": "TEXT NOT NULL DEFAULT ''",
    "lat": "REAL",
    "lon": "REAL",
    "status": "TEXT NOT NULL DEFAULT 'available'",
    "last_seen": "TEXT NOT NULL DEFAULT ''",
    "url_hash": "TEXT NOT NULL DEFAULT ''",
}


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _create_v2_tables(con: sqlite3.Connection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS chats (
            chat_id TEXT PRIMARY KEY,
            language TEXT NOT NULL DEFAULT '',
            active_search_id INTEGER,
            quiet_start TEXT NOT NULL DEFAULT '',
            quiet_end TEXT NOT NULL DEFAULT '',
            digest_time TEXT NOT NULL DEFAULT '08:00',
            updated_at TEXT NOT NULL DEFAULT ''
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS searches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT 'Default',
            min_price INTEGER NOT NULL DEFAULT 0,
            max_price INTEGER NOT NULL DEFAULT 0,
            min_sqm INTEGER NOT NULL DEFAULT 0,
            max_sqm INTEGER NOT NULL DEFAULT 0,
            min_rooms INTEGER NOT NULL DEFAULT 0,
            max_rooms INTEGER NOT NULL DEFAULT 0,
            min_bedrooms INTEGER NOT NULL DEFAULT 0,
            max_bedrooms INTEGER NOT NULL DEFAULT 0,
            min_year INTEGER NOT NULL DEFAULT 0,
            max_year INTEGER NOT NULL DEFAULT 0,
            radius_km INTEGER NOT NULL DEFAULT 0,
            cities TEXT NOT NULL DEFAULT '',
            object_types TEXT NOT NULL DEFAULT '',
            energy_labels TEXT NOT NULL DEFAULT '',
            publication_days INTEGER NOT NULL DEFAULT 0,
            delivery_mode TEXT NOT NULL DEFAULT 'instant',
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_searches_chat_id ON searches(chat_id)")
    con.execute("""
        CREATE TABLE IF NOT EXISTS seen_listings (
            url TEXT PRIMARY KEY,
            address TEXT NOT NULL DEFAULT '',
            city TEXT NOT NULL DEFAULT '',
            postcode TEXT NOT NULL DEFAULT '',
            neighborhood TEXT NOT NULL DEFAULT '',
            price INTEGER NOT NULL DEFAULT 0,
            sqm INTEGER NOT NULL DEFAULT -1,
            rooms INTEGER,
            bedrooms INTEGER,
            energy_label TEXT NOT NULL DEFAULT '',
            year INTEGER,
            photo_url TEXT NOT NULL DEFAULT '',
            lat REAL,
            lon REAL,
            status TEXT NOT NULL DEFAULT 'available',
            first_seen TEXT NOT NULL DEFAULT '',
            last_seen TEXT NOT NULL DEFAULT '',
            url_hash TEXT NOT NULL DEFAULT ''
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS search_seen (
            search_id INTEGER NOT NULL,
            url TEXT NOT NULL,
            seen_at TEXT NOT NULL,
            PRIMARY KEY (search_id, url)
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS search_state (
            search_id INTEGER PRIMARY KEY,
            failures INTEGER NOT NULL DEFAULT 0,
            next_run_at TEXT,
            last_success_at TEXT,
            last_error TEXT,
            last_result_count INTEGER,
            was_failing INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT ''
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL,
            price INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'available',
            recorded_at TEXT NOT NULL
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_price_history_url ON price_history(url)")
    con.execute("""
        CREATE TABLE IF NOT EXISTS user_listings (
            chat_id TEXT NOT NULL,
            url TEXT NOT NULL,
            watched INTEGER NOT NULL DEFAULT 0,
            muted INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (chat_id, url)
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS pending_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL,
            search_id INTEGER NOT NULL,
            url TEXT NOT NULL,
            event_type TEXT NOT NULL DEFAULT 'new_listing',
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)


def _is_v1_searches_table(con: sqlite3.Connection) -> bool:
    cols = {row[1] for row in con.execute("PRAGMA table_info(searches)")}
    return bool(cols) and "id" not in cols and "chat_id" in cols


def _migrate_v1_to_v2(con: sqlite3.Connection) -> None:
    now = _now_iso()
    con.execute("ALTER TABLE searches RENAME TO searches_v1")

    has_old_search_seen = (
        con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='search_seen'").fetchone() is not None
    )
    if has_old_search_seen:
        seen_cols = {row[1] for row in con.execute("PRAGMA table_info(search_seen)")}
        if "chat_id" in seen_cols and "search_id" not in seen_cols:
            con.execute("ALTER TABLE search_seen RENAME TO search_seen_v1")
        else:
            has_old_search_seen = False

    _create_v2_tables(con)

    old_cols = {row[1] for row in con.execute("PRAGMA table_info(searches_v1)")}
    select_fields = [
        "chat_id",
        "language" if "language" in old_cols else "''",
        "min_price" if "min_price" in old_cols else "0",
        "max_price" if "max_price" in old_cols else "0",
        "min_sqm" if "min_sqm" in old_cols else "0",
        "max_sqm" if "max_sqm" in old_cols else "0",
        "min_rooms" if "min_rooms" in old_cols else "0",
        "max_rooms" if "max_rooms" in old_cols else "0",
        "min_bedrooms" if "min_bedrooms" in old_cols else "0",
        "max_bedrooms" if "max_bedrooms" in old_cols else "0",
        "min_year" if "min_year" in old_cols else "0",
        "max_year" if "max_year" in old_cols else "0",
        "radius_km" if "radius_km" in old_cols else "0",
        "cities" if "cities" in old_cols else "''",
        "object_types" if "object_types" in old_cols else "''",
        "energy_labels" if "energy_labels" in old_cols else "''",
        "publication_days" if "publication_days" in old_cols else "0",
        "active" if "active" in old_cols else "1",
        "updated_at" if "updated_at" in old_cols else f"'{now}'",
    ]
    rows = con.execute(f"SELECT {', '.join(select_fields)} FROM searches_v1").fetchall()

    chat_to_search_id: dict[str, int] = {}
    for row in rows:
        chat_id = str(row[0])
        language = row[1] or ""
        cur = con.execute(
            """INSERT INTO searches
                (chat_id, name, min_price, max_price, min_sqm, max_sqm, min_rooms, max_rooms,
                 min_bedrooms, max_bedrooms, min_year, max_year, radius_km, cities, object_types,
                 energy_labels, publication_days, delivery_mode, active, created_at, updated_at)
                VALUES (?, 'Default', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'instant', ?, ?, ?)""",
            (
                chat_id, row[2], row[3], row[4], row[5], row[6], row[7],
                row[8], row[9], row[10], row[11], row[12], row[13], row[14],
                row[15], row[16], row[17], row[18] or now, row[18] or now,
            ),
        )
        search_id = cur.lastrowid
        chat_to_search_id[chat_id] = search_id
        con.execute(
            """INSERT OR REPLACE INTO chats (chat_id, language, active_search_id, updated_at)
               VALUES (?, ?, ?, ?)""",
            (chat_id, language, search_id, row[18] or now),
        )

    if has_old_search_seen:
        old_seen_rows = con.execute("SELECT chat_id, url, seen_at FROM search_seen_v1").fetchall()
        for chat_id, url, seen_at in old_seen_rows:
            sid = chat_to_search_id.get(str(chat_id))
            if sid is not None:
                con.execute(
                    "INSERT OR IGNORE INTO search_seen (search_id, url, seen_at) VALUES (?, ?, ?)",
                    (sid, url, seen_at),
                )
        con.execute("DROP TABLE search_seen_v1")

    con.execute("DROP TABLE searches_v1")


def _ensure_extra_columns(con: sqlite3.Connection) -> None:
    existing_search_cols = {row[1] for row in con.execute("PRAGMA table_info(searches)")}
    for name, definition in SEARCH_COLUMNS.items():
        if name not in existing_search_cols:
            con.execute(f"ALTER TABLE searches ADD COLUMN {name} {definition}")

    existing_listing_cols = {row[1] for row in con.execute("PRAGMA table_info(seen_listings)")}
    for name, definition in LISTING_EXTRA_COLUMNS.items():
        if name not in existing_listing_cols:
            con.execute(f"ALTER TABLE seen_listings ADD COLUMN {name} {definition}")

    # Backfill url_hash and seed initial price_history for existing seen_listings
    rows = con.execute("SELECT url, price, first_seen FROM seen_listings WHERE url_hash = ''").fetchall()
    for url, price, first_seen in rows:
        h = url_hash(url)
        con.execute(
            "UPDATE seen_listings SET url_hash = ?, last_seen = COALESCE(NULLIF(last_seen, ''), ?) WHERE url = ?",
            (h, first_seen or _now_iso(), url),
        )
        if price and con.execute("SELECT 1 FROM price_history WHERE url = ? LIMIT 1", (url,)).fetchone() is None:
            con.execute(
                "INSERT INTO price_history (url, price, status, recorded_at) VALUES (?, ?, 'available', ?)",
                (url, price, first_seen or _now_iso()),
            )
    con.execute("CREATE INDEX IF NOT EXISTS idx_seen_listings_url_hash ON seen_listings(url_hash)")


def init(db_path: str) -> None:
    if db_path != ":memory:":
        parent = os.path.dirname(db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
    with _connect(db_path) as con:
        con.execute("PRAGMA journal_mode=WAL")
        if _is_v1_searches_table(con):
            _migrate_v1_to_v2(con)
        else:
            _create_v2_tables(con)
        _ensure_extra_columns(con)
        con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


# --- Chat settings ---


def get_chat(db_path: str, chat_id: str | int) -> dict | None:
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT chat_id, language, active_search_id, quiet_start, quiet_end, digest_time
               FROM chats WHERE chat_id = ?""",
            (str(chat_id),),
        ).fetchone()
    if not row:
        return None
    return {
        "chat_id": row[0],
        "language": row[1],
        "active_search_id": row[2],
        "quiet_start": row[3],
        "quiet_end": row[4],
        "digest_time": row[5] or "08:00",
    }


def upsert_chat(
    db_path: str,
    chat_id: str | int,
    *,
    language: str | None = None,
    active_search_id: int | None = None,
    quiet_start: str | None = None,
    quiet_end: str | None = None,
    digest_time: str | None = None,
) -> dict:
    existing = get_chat(db_path, chat_id) or {
        "chat_id": str(chat_id),
        "language": "",
        "active_search_id": None,
        "quiet_start": "",
        "quiet_end": "",
        "digest_time": "08:00",
    }
    merged = {
        "chat_id": str(chat_id),
        "language": existing["language"] if language is None else language,
        "active_search_id": existing["active_search_id"] if active_search_id is None else active_search_id,
        "quiet_start": existing["quiet_start"] if quiet_start is None else quiet_start,
        "quiet_end": existing["quiet_end"] if quiet_end is None else quiet_end,
        "digest_time": existing["digest_time"] if digest_time is None else digest_time,
    }
    now = _now_iso()
    with _connect(db_path) as con:
        con.execute(
            """INSERT INTO chats (chat_id, language, active_search_id, quiet_start, quiet_end, digest_time, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(chat_id) DO UPDATE SET
                 language=excluded.language,
                 active_search_id=excluded.active_search_id,
                 quiet_start=excluded.quiet_start,
                 quiet_end=excluded.quiet_end,
                 digest_time=excluded.digest_time,
                 updated_at=excluded.updated_at""",
            (
                merged["chat_id"],
                merged["language"],
                merged["active_search_id"],
                merged["quiet_start"],
                merged["quiet_end"],
                merged["digest_time"],
                now,
            ),
        )
    return merged


def list_chats(db_path: str) -> list[dict]:
    with _connect(db_path) as con:
        rows = con.execute(
            "SELECT chat_id, language, active_search_id, quiet_start, quiet_end, digest_time FROM chats ORDER BY chat_id"
        ).fetchall()
    return [
        {
            "chat_id": r[0],
            "language": r[1],
            "active_search_id": r[2],
            "quiet_start": r[3],
            "quiet_end": r[4],
            "digest_time": r[5] or "08:00",
        }
        for r in rows
    ]


# --- Multi-search CRUD ---


_SEARCH_SELECT = """
    SELECT s.id, s.chat_id, COALESCE(c.language, ''), s.name,
           s.min_price, s.max_price, s.min_sqm, s.max_sqm,
           s.min_rooms, s.max_rooms, s.min_bedrooms, s.max_bedrooms,
           s.min_year, s.max_year, s.radius_km, s.cities,
           s.object_types, s.energy_labels, s.publication_days,
           s.delivery_mode, s.active
    FROM searches s
    LEFT JOIN chats c ON c.chat_id = s.chat_id
"""


def _row_to_search(row) -> dict:
    return {
        "id": row[0],
        "chat_id": row[1],
        "language": row[2],
        "name": row[3] or "Default",
        "min_price": row[4],
        "max_price": row[5],
        "min_sqm": row[6],
        "max_sqm": row[7],
        "min_rooms": row[8],
        "max_rooms": row[9],
        "min_bedrooms": row[10],
        "max_bedrooms": row[11],
        "min_year": row[12],
        "max_year": row[13],
        "radius_km": row[14],
        "cities": _split(row[15]),
        "object_types": _split(row[16]),
        "energy_labels": _split(row[17]),
        "publication_days": row[18],
        "delivery_mode": row[19] or "instant",
        "active": bool(row[20]),
    }


def list_searches(db_path: str, chat_id: str | int | None = None) -> list[dict]:
    with _connect(db_path) as con:
        if chat_id is None:
            rows = con.execute(_SEARCH_SELECT + " ORDER BY s.chat_id, s.id").fetchall()
        else:
            rows = con.execute(_SEARCH_SELECT + " WHERE s.chat_id = ? ORDER BY s.id", (str(chat_id),)).fetchall()
    return [_row_to_search(row) for row in rows]


def get_search_by_id(db_path: str, search_id: int) -> dict | None:
    with _connect(db_path) as con:
        row = con.execute(_SEARCH_SELECT + " WHERE s.id = ?", (int(search_id),)).fetchone()
    return _row_to_search(row) if row else None


def get_search(db_path: str, chat_id: str | int) -> dict | None:
    """Return the currently selected (active) search for chat_id, or the first search."""
    chat = get_chat(db_path, chat_id)
    if chat and chat["active_search_id"]:
        found = get_search_by_id(db_path, chat["active_search_id"])
        if found and found["chat_id"] == str(chat_id):
            return found
    searches = list_searches(db_path, chat_id)
    return searches[0] if searches else None


def create_search(db_path: str, chat_id: str | int, search: dict | None = None, *, select: bool = True) -> dict:
    payload = dict(search or {})
    cid = str(chat_id)
    now = _now_iso()
    name = (payload.get("name") or "Default").strip() or "Default"
    language = payload.get("language")

    existing_chat = get_chat(db_path, cid)
    if existing_chat is None:
        upsert_chat(db_path, cid, language=language or "")
    elif language is not None and language != existing_chat["language"]:
        upsert_chat(db_path, cid, language=language)

    with _connect(db_path) as con:
        cur = con.execute(
            """INSERT INTO searches
                (chat_id, name, min_price, max_price, min_sqm, max_sqm, min_rooms, max_rooms,
                 min_bedrooms, max_bedrooms, min_year, max_year, radius_km, cities, object_types,
                 energy_labels, publication_days, delivery_mode, active, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                cid,
                name,
                int(payload.get("min_price", 0) or 0),
                int(payload.get("max_price", 0) or 0),
                int(payload.get("min_sqm", 0) or 0),
                int(payload.get("max_sqm", 0) or 0),
                int(payload.get("min_rooms", 0) or 0),
                int(payload.get("max_rooms", 0) or 0),
                int(payload.get("min_bedrooms", 0) or 0),
                int(payload.get("max_bedrooms", 0) or 0),
                int(payload.get("min_year", 0) or 0),
                int(payload.get("max_year", 0) or 0),
                int(payload.get("radius_km", 0) or 0),
                ",".join(_clean(payload.get("cities", []))),
                ",".join(_clean(payload.get("object_types", []))),
                ",".join(_clean_upper(payload.get("energy_labels", []))),
                int(payload.get("publication_days", 0) or 0),
                payload.get("delivery_mode") or "instant",
                int(bool(payload.get("active", False))),
                now,
                now,
            ),
        )
        search_id = cur.lastrowid

    if select:
        upsert_chat(db_path, cid, active_search_id=search_id)
    return get_search_by_id(db_path, search_id)


def update_search(db_path: str, search_id: int, search: dict) -> dict | None:
    existing = get_search_by_id(db_path, search_id)
    if not existing:
        return None
    now = _now_iso()
    name = (search.get("name", existing["name"]) or "Default").strip() or "Default"
    if "language" in search and search["language"]:
        upsert_chat(db_path, existing["chat_id"], language=search["language"])

    with _connect(db_path) as con:
        con.execute(
            """UPDATE searches SET
                 name=?, min_price=?, max_price=?, min_sqm=?, max_sqm=?,
                 min_rooms=?, max_rooms=?, min_bedrooms=?, max_bedrooms=?,
                 min_year=?, max_year=?, radius_km=?, cities=?, object_types=?,
                 energy_labels=?, publication_days=?, delivery_mode=?, active=?, updated_at=?
               WHERE id=?""",
            (
                name,
                int(search.get("min_price", existing["min_price"]) or 0),
                int(search.get("max_price", existing["max_price"]) or 0),
                int(search.get("min_sqm", existing["min_sqm"]) or 0),
                int(search.get("max_sqm", existing["max_sqm"]) or 0),
                int(search.get("min_rooms", existing["min_rooms"]) or 0),
                int(search.get("max_rooms", existing["max_rooms"]) or 0),
                int(search.get("min_bedrooms", existing["min_bedrooms"]) or 0),
                int(search.get("max_bedrooms", existing["max_bedrooms"]) or 0),
                int(search.get("min_year", existing["min_year"]) or 0),
                int(search.get("max_year", existing["max_year"]) or 0),
                int(search.get("radius_km", existing["radius_km"]) or 0),
                ",".join(_clean(search.get("cities", existing["cities"]))),
                ",".join(_clean(search.get("object_types", existing["object_types"]))),
                ",".join(_clean_upper(search.get("energy_labels", existing["energy_labels"]))),
                int(search.get("publication_days", existing["publication_days"]) or 0),
                search.get("delivery_mode", existing["delivery_mode"]) or "instant",
                int(bool(search.get("active", existing["active"]))),
                now,
                int(search_id),
            ),
        )
    return get_search_by_id(db_path, search_id)


def save_search(db_path: str, chat_id: str | int, search: dict) -> dict:
    """Update search by id (or active search for chat), or create one if none exists."""
    search_id = search.get("id")
    if search_id:
        updated = update_search(db_path, int(search_id), search)
        if updated:
            return updated
    current = get_search(db_path, chat_id)
    if current:
        return update_search(db_path, current["id"], search)
    return create_search(db_path, chat_id, search, select=True)


def delete_search(db_path: str, search_id: int) -> bool:
    existing = get_search_by_id(db_path, search_id)
    if not existing:
        return False
    cid = existing["chat_id"]
    with _connect(db_path) as con:
        con.execute("DELETE FROM search_seen WHERE search_id = ?", (int(search_id),))
        con.execute("DELETE FROM search_state WHERE search_id = ?", (int(search_id),))
        con.execute("DELETE FROM pending_notifications WHERE search_id = ?", (int(search_id),))
        con.execute("DELETE FROM searches WHERE id = ?", (int(search_id),))
    remaining = list_searches(db_path, cid)
    next_active = remaining[0]["id"] if remaining else None
    upsert_chat(db_path, cid, active_search_id=next_active)
    return True


def set_active_search_for_chat(db_path: str, chat_id: str | int, search_id: int) -> dict | None:
    found = get_search_by_id(db_path, search_id)
    if not found or found["chat_id"] != str(chat_id):
        return None
    upsert_chat(db_path, chat_id, active_search_id=found["id"])
    return found


def get_active_searches(db_path: str) -> list[dict]:
    with _connect(db_path) as con:
        rows = con.execute(_SEARCH_SELECT + " WHERE s.active = 1 ORDER BY s.id").fetchall()
    return [_row_to_search(row) for row in rows]


# --- Seen listings & price history ---


def is_seeded(db_path: str) -> bool:
    with _connect(db_path) as con:
        return con.execute("SELECT 1 FROM seen_listings LIMIT 1").fetchone() is not None


def _resolve_search_id(db_path: str, chat_or_search_id: str | int, *, is_search_id: bool = False) -> int | None:
    if is_search_id:
        return int(chat_or_search_id)
    # Backwards-compatible: accept chat_id and resolve active search
    current = get_search(db_path, chat_or_search_id)
    return current["id"] if current else None


def is_search_seeded(db_path: str, chat_id: str | int, *, search_id: int | None = None) -> bool:
    sid = search_id if search_id is not None else _resolve_search_id(db_path, chat_id)
    if sid is None:
        return False
    with _connect(db_path) as con:
        return con.execute("SELECT 1 FROM search_seen WHERE search_id = ? LIMIT 1", (sid,)).fetchone() is not None


def is_new(db_path: str, url: str) -> bool:
    with _connect(db_path) as con:
        return con.execute("SELECT 1 FROM seen_listings WHERE url = ?", (url,)).fetchone() is None


def get_listing(db_path: str, url: str) -> dict | None:
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT url, address, city, postcode, neighborhood, price, sqm, rooms, bedrooms,
                      energy_label, year, photo_url, lat, lon, status, first_seen, last_seen, url_hash
               FROM seen_listings WHERE url = ?""",
            (url,),
        ).fetchone()
    return _row_to_listing(row) if row else None


def get_listing_by_hash(db_path: str, h: str) -> dict | None:
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT url, address, city, postcode, neighborhood, price, sqm, rooms, bedrooms,
                      energy_label, year, photo_url, lat, lon, status, first_seen, last_seen, url_hash
               FROM seen_listings WHERE url_hash = ?""",
            (h,),
        ).fetchone()
    return _row_to_listing(row) if row else None


def _row_to_listing(row) -> dict:
    return {
        "url": row[0],
        "address": row[1],
        "city": row[2],
        "postcode": row[3],
        "neighborhood": row[4],
        "price": row[5],
        "sqm": row[6],
        "rooms": row[7],
        "bedrooms": row[8],
        "energy_label": row[9],
        "year": row[10],
        "photo_url": row[11],
        "lat": row[12],
        "lon": row[13],
        "status": row[14] or "available",
        "first_seen": row[15],
        "last_seen": row[16],
        "url_hash": row[17] or url_hash(row[0]),
    }


def upsert_listing(db_path: str, listing: dict) -> dict:
    """Insert or update a listing and append to price_history if price or status changed.

    Returns a dict with `previous_price`, `previous_status`, `price_changed`, `status_changed`.
    """
    now = _now_iso()
    url = listing["url"]
    h = url_hash(url)
    new_price = int(listing.get("price") or 0)
    new_status = str(listing.get("status") or "available")

    with _connect(db_path) as con:
        existing = con.execute("SELECT price, status FROM seen_listings WHERE url = ?", (url,)).fetchone()
        if existing is None:
            con.execute(
                """INSERT INTO seen_listings
                    (url, address, city, postcode, neighborhood, price, sqm, rooms, bedrooms,
                     energy_label, year, photo_url, lat, lon, status, first_seen, last_seen, url_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    url,
                    listing.get("address", ""),
                    listing.get("city", ""),
                    listing.get("postcode", ""),
                    listing.get("neighborhood", ""),
                    new_price,
                    int(listing.get("sqm", -1)),
                    listing.get("rooms"),
                    listing.get("bedrooms"),
                    listing.get("energy_label", ""),
                    listing.get("year"),
                    listing.get("photo_url", ""),
                    listing.get("lat"),
                    listing.get("lon"),
                    new_status,
                    now,
                    now,
                    h,
                ),
            )
            if new_price > 0:
                con.execute(
                    "INSERT INTO price_history (url, price, status, recorded_at) VALUES (?, ?, ?, ?)",
                    (url, new_price, new_status, now),
                )
            return {
                "previous_price": None,
                "previous_status": None,
                "price_changed": False,
                "status_changed": False,
            }

        prev_price, prev_status = existing[0], existing[1] or "available"
        price_changed = new_price > 0 and prev_price > 0 and new_price != prev_price
        status_changed = new_status != prev_status
        effective_price = new_price if new_price > 0 else prev_price

        con.execute(
            """UPDATE seen_listings SET
                 address = COALESCE(NULLIF(?, ''), address),
                 city = COALESCE(NULLIF(?, ''), city),
                 postcode = COALESCE(NULLIF(?, ''), postcode),
                 neighborhood = COALESCE(NULLIF(?, ''), neighborhood),
                 price = ?,
                 sqm = CASE WHEN ? >= 0 THEN ? ELSE sqm END,
                 rooms = COALESCE(?, rooms),
                 bedrooms = COALESCE(?, bedrooms),
                 energy_label = COALESCE(NULLIF(?, ''), energy_label),
                 year = COALESCE(?, year),
                 photo_url = COALESCE(NULLIF(?, ''), photo_url),
                 lat = COALESCE(?, lat),
                 lon = COALESCE(?, lon),
                 status = ?,
                 last_seen = ?,
                 url_hash = ?
               WHERE url = ?""",
            (
                listing.get("address", ""),
                listing.get("city", ""),
                listing.get("postcode", ""),
                listing.get("neighborhood", ""),
                effective_price,
                int(listing.get("sqm", -1)),
                int(listing.get("sqm", -1)),
                listing.get("rooms"),
                listing.get("bedrooms"),
                listing.get("energy_label", ""),
                listing.get("year"),
                listing.get("photo_url", ""),
                listing.get("lat"),
                listing.get("lon"),
                new_status,
                now,
                h,
                url,
            ),
        )
        if price_changed or status_changed:
            con.execute(
                "INSERT INTO price_history (url, price, status, recorded_at) VALUES (?, ?, ?, ?)",
                (url, effective_price, new_status, now),
            )
        return {
            "previous_price": prev_price,
            "previous_status": prev_status,
            "price_changed": price_changed,
            "status_changed": status_changed,
        }


def mark_seen(db_path: str, listing: dict) -> None:
    upsert_listing(db_path, listing)


def get_price_history(db_path: str, url: str) -> list[dict]:
    with _connect(db_path) as con:
        rows = con.execute(
            "SELECT price, status, recorded_at FROM price_history WHERE url = ? ORDER BY id ASC",
            (url,),
        ).fetchall()
    return [{"price": r[0], "status": r[1], "recorded_at": r[2]} for r in rows]


def is_new_for_search(db_path: str, chat_id: str | int, url: str, *, search_id: int | None = None) -> bool:
    sid = search_id if search_id is not None else _resolve_search_id(db_path, chat_id)
    if sid is None:
        return True
    with _connect(db_path) as con:
        return con.execute("SELECT 1 FROM search_seen WHERE search_id = ? AND url = ?", (sid, url)).fetchone() is None


def get_seen_urls_for_search(db_path: str, chat_id: str | int, *, search_id: int | None = None) -> set[str]:
    sid = search_id if search_id is not None else _resolve_search_id(db_path, chat_id)
    if sid is None:
        return set()
    with _connect(db_path) as con:
        rows = con.execute("SELECT url FROM search_seen WHERE search_id = ?", (sid,)).fetchall()
    return {row[0] for row in rows}


def mark_search_seen(db_path: str, chat_id: str | int, url: str, *, search_id: int | None = None) -> None:
    sid = search_id if search_id is not None else _resolve_search_id(db_path, chat_id)
    if sid is None:
        created = create_search(db_path, chat_id, {}, select=True)
        sid = created["id"]
    with _connect(db_path) as con:
        con.execute(
            "INSERT OR IGNORE INTO search_seen (search_id, url, seen_at) VALUES (?, ?, ?)",
            (sid, url, _now_iso()),
        )


def list_listings(
    db_path: str,
    *,
    chat_id: str | None = None,
    city: str | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    watched_only: bool = False,
    include_muted: bool = False,
    query: str | None = None,
    limit: int = 200,
) -> list[dict]:
    sql = """
        SELECT l.url, l.address, l.city, l.postcode, l.neighborhood, l.price, l.sqm,
               l.rooms, l.bedrooms, l.energy_label, l.year, l.photo_url, l.lat, l.lon,
               l.status, l.first_seen, l.last_seen, l.url_hash,
               COALESCE(u.watched, 0), COALESCE(u.muted, 0)
        FROM seen_listings l
        LEFT JOIN user_listings u ON u.url = l.url AND (? IS NULL OR u.chat_id = ?)
        WHERE 1=1
    """
    params: list = [chat_id, chat_id]
    if city:
        sql += " AND LOWER(l.city) LIKE ?"
        params.append(f"%{city.strip().lower()}%")
    if min_price:
        sql += " AND l.price >= ?"
        params.append(int(min_price))
    if max_price:
        sql += " AND l.price <= ?"
        params.append(int(max_price))
    if watched_only:
        sql += " AND COALESCE(u.watched, 0) = 1"
    if not include_muted:
        sql += " AND COALESCE(u.muted, 0) = 0"
    if query:
        q = f"%{query.strip().lower()}%"
        sql += " AND (LOWER(l.address) LIKE ? OR LOWER(l.city) LIKE ? OR LOWER(l.neighborhood) LIKE ?)"
        params.extend([q, q, q])
    sql += " ORDER BY l.last_seen DESC, l.first_seen DESC LIMIT ?"
    params.append(int(limit))

    with _connect(db_path) as con:
        rows = con.execute(sql, params).fetchall()
    result = []
    for row in rows:
        item = _row_to_listing(row[:18])
        item["watched"] = bool(row[18])
        item["muted"] = bool(row[19])
        result.append(item)
    return result


# --- User listing actions (watch / mute) ---


def set_user_listing_flag(
    db_path: str,
    chat_id: str | int,
    url: str,
    *,
    watched: bool | None = None,
    muted: bool | None = None,
) -> dict:
    cid = str(chat_id)
    current = get_user_listing_flags(db_path, cid, url)
    new_watched = current["watched"] if watched is None else bool(watched)
    new_muted = current["muted"] if muted is None else bool(muted)
    if watched is True:
        new_muted = False
    elif muted is True:
        new_watched = False

    with _connect(db_path) as con:
        con.execute(
            """INSERT INTO user_listings (chat_id, url, watched, muted, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(chat_id, url) DO UPDATE SET
                 watched=excluded.watched,
                 muted=excluded.muted,
                 updated_at=excluded.updated_at""",
            (cid, url, int(new_watched), int(new_muted), _now_iso()),
        )
    return {"watched": new_watched, "muted": new_muted}


def get_user_listing_flags(db_path: str, chat_id: str | int, url: str) -> dict:
    with _connect(db_path) as con:
        row = con.execute(
            "SELECT watched, muted FROM user_listings WHERE chat_id = ? AND url = ?",
            (str(chat_id), url),
        ).fetchone()
    if not row:
        return {"watched": False, "muted": False}
    return {"watched": bool(row[0]), "muted": bool(row[1])}


def get_watched_listings(db_path: str, chat_id: str | int | None = None) -> list[dict]:
    with _connect(db_path) as con:
        if chat_id is None:
            rows = con.execute(
                """SELECT u.chat_id, l.url, l.address, l.city, l.postcode, l.neighborhood, l.price,
                          l.sqm, l.rooms, l.bedrooms, l.energy_label, l.year, l.photo_url, l.lat,
                          l.lon, l.status, l.first_seen, l.last_seen, l.url_hash
                   FROM user_listings u
                   JOIN seen_listings l ON l.url = u.url
                   WHERE u.watched = 1
                   ORDER BY u.updated_at DESC"""
            ).fetchall()
        else:
            rows = con.execute(
                """SELECT u.chat_id, l.url, l.address, l.city, l.postcode, l.neighborhood, l.price,
                          l.sqm, l.rooms, l.bedrooms, l.energy_label, l.year, l.photo_url, l.lat,
                          l.lon, l.status, l.first_seen, l.last_seen, l.url_hash
                   FROM user_listings u
                   JOIN seen_listings l ON l.url = u.url
                   WHERE u.watched = 1 AND u.chat_id = ?
                   ORDER BY u.updated_at DESC""",
                (str(chat_id),),
            ).fetchall()
    results = []
    for row in rows:
        item = _row_to_listing(row[1:])
        item["chat_id"] = row[0]
        item["watched"] = True
        results.append(item)
    return results


# --- Persistent search_state (backoff & health) ---


def get_search_state(db_path: str, search_id: int) -> dict:
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT search_id, failures, next_run_at, last_success_at, last_error,
                      last_result_count, was_failing
               FROM search_state WHERE search_id = ?""",
            (int(search_id),),
        ).fetchone()
    if not row:
        return {
            "search_id": int(search_id),
            "failures": 0,
            "next_run_at": None,
            "last_success_at": None,
            "last_error": None,
            "last_result_count": None,
            "was_failing": False,
        }
    return {
        "search_id": row[0],
        "failures": row[1],
        "next_run_at": row[2],
        "last_success_at": row[3],
        "last_error": row[4],
        "last_result_count": row[5],
        "was_failing": bool(row[6]),
    }


def save_search_state(
    db_path: str,
    search_id: int,
    *,
    failures: int,
    next_run_at: str | None,
    last_success_at: str | None,
    last_error: str | None,
    last_result_count: int | None,
    was_failing: bool,
) -> None:
    with _connect(db_path) as con:
        con.execute(
            """INSERT INTO search_state
                (search_id, failures, next_run_at, last_success_at, last_error,
                 last_result_count, was_failing, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(search_id) DO UPDATE SET
                 failures=excluded.failures,
                 next_run_at=excluded.next_run_at,
                 last_success_at=excluded.last_success_at,
                 last_error=excluded.last_error,
                 last_result_count=excluded.last_result_count,
                 was_failing=excluded.was_failing,
                 updated_at=excluded.updated_at""",
            (
                int(search_id),
                int(failures),
                next_run_at,
                last_success_at,
                last_error,
                last_result_count,
                int(bool(was_failing)),
                _now_iso(),
            ),
        )


# --- Pending notifications (quiet hours / digest queue) ---


def enqueue_notification(
    db_path: str,
    chat_id: str | int,
    search_id: int,
    url: str,
    event_type: str,
    payload: dict,
) -> None:
    with _connect(db_path) as con:
        con.execute(
            """INSERT INTO pending_notifications
                (chat_id, search_id, url, event_type, payload_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (str(chat_id), int(search_id), url, event_type, json.dumps(payload), _now_iso()),
        )


def list_pending_notifications(db_path: str, chat_id: str | int | None = None) -> list[dict]:
    with _connect(db_path) as con:
        if chat_id is None:
            rows = con.execute(
                """SELECT id, chat_id, search_id, url, event_type, payload_json, created_at
                   FROM pending_notifications ORDER BY id ASC"""
            ).fetchall()
        else:
            rows = con.execute(
                """SELECT id, chat_id, search_id, url, event_type, payload_json, created_at
                   FROM pending_notifications WHERE chat_id = ? ORDER BY id ASC""",
                (str(chat_id),),
            ).fetchall()
    return [
        {
            "id": r[0],
            "chat_id": r[1],
            "search_id": r[2],
            "url": r[3],
            "event_type": r[4],
            "payload": json.loads(r[5]),
            "created_at": r[6],
        }
        for r in rows
    ]


def delete_pending_notifications(db_path: str, ids: list[int]) -> None:
    if not ids:
        return
    placeholders = ",".join("?" for _ in ids)
    with _connect(db_path) as con:
        con.execute(f"DELETE FROM pending_notifications WHERE id IN ({placeholders})", ids)


def _split(value: str) -> list[str]:
    return [x for x in value.split(",") if x]


def _clean(values) -> list[str]:
    return [str(x).strip().lower() for x in values if str(x).strip()]


def _clean_upper(values) -> list[str]:
    return [str(x).strip().upper() for x in values if str(x).strip()]


@contextmanager
def _connect(db_path: str):
    con = sqlite3.connect(db_path, timeout=30.0)
    con.execute("PRAGMA busy_timeout=5000")
    try:
        yield con
        con.commit()
    finally:
        con.close()
