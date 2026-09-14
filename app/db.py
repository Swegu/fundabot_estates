import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone


def init(db_path: str) -> None:
    with _connect(db_path) as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS seen_listings (
                url TEXT PRIMARY KEY,
                address TEXT,
                city TEXT,
                price INTEGER,
                sqm INTEGER,
                first_seen TEXT
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS searches (
                chat_id TEXT PRIMARY KEY,
                min_price INTEGER NOT NULL DEFAULT 0,
                max_price INTEGER NOT NULL DEFAULT 0,
                min_sqm INTEGER NOT NULL DEFAULT 0,
                cities TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            )
            """
        )


def is_seeded(db_path: str) -> bool:
    with _connect(db_path) as con:
        row = con.execute("SELECT 1 FROM seen_listings LIMIT 1").fetchone()
        return row is not None


def is_new(db_path: str, url: str) -> bool:
    with _connect(db_path) as con:
        row = con.execute("SELECT 1 FROM seen_listings WHERE url = ?", (url,)).fetchone()
        return row is None


def mark_seen(db_path: str, listing: dict) -> None:
    with _connect(db_path) as con:
        con.execute(
            """
            INSERT OR IGNORE INTO seen_listings (url, address, city, price, sqm, first_seen)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                listing["url"], listing["address"], listing["city"],
                listing["price"], listing["sqm"], datetime.now(timezone.utc).isoformat(),
            ),
        )


def get_search(db_path: str, chat_id: str):
    with _connect(db_path) as con:
        row = con.execute(
            "SELECT chat_id, min_price, max_price, min_sqm, cities, active FROM searches WHERE chat_id = ?",
            (str(chat_id),),
        ).fetchone()
    if not row:
        return None
    return {
        "chat_id": row[0], "min_price": row[1], "max_price": row[2],
        "min_sqm": row[3], "cities": [x for x in row[4].split(",") if x], "active": bool(row[5]),
    }


def save_search(db_path: str, chat_id: str, search: dict) -> None:
    now = datetime.now(timezone.utc).isoformat()
    cities = ",".join(x.strip().lower() for x in search.get("cities", []) if x.strip())
    with _connect(db_path) as con:
        con.execute(
            """
            INSERT INTO searches (chat_id, min_price, max_price, min_sqm, cities, active, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET
              min_price=excluded.min_price, max_price=excluded.max_price,
              min_sqm=excluded.min_sqm, cities=excluded.cities,
              active=excluded.active, updated_at=excluded.updated_at
            """,
            (str(chat_id), int(search.get("min_price", 0)), int(search.get("max_price", 0)),
             int(search.get("min_sqm", 0)), cities, int(bool(search.get("active", True))), now),
        )


def set_active(db_path: str, chat_id: str, active: bool) -> None:
    with _connect(db_path) as con:
        con.execute("UPDATE searches SET active = ?, updated_at = ? WHERE chat_id = ?",
                    (int(active), datetime.now(timezone.utc).isoformat(), str(chat_id)))


def get_active_searches(db_path: str) -> list[dict]:
    with _connect(db_path) as con:
        rows = con.execute(
            "SELECT chat_id, min_price, max_price, min_sqm, cities FROM searches WHERE active = 1"
        ).fetchall()
    return [
        {"chat_id": r[0], "min_price": r[1], "max_price": r[2], "min_sqm": r[3],
         "cities": [x for x in r[4].split(",") if x]}
        for r in rows
    ]


@contextmanager
def _connect(db_path: str):
    con = sqlite3.connect(db_path)
    try:
        yield con
        con.commit()
    finally:
        con.close()
