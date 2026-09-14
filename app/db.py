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


def is_seeded(db_path: str) -> bool:
    """True once at least one listing has ever been recorded (first-run guard)."""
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
                listing["url"],
                listing["address"],
                listing["city"],
                listing["price"],
                listing["sqm"],
                datetime.now(timezone.utc).isoformat(),
            ),
        )


@contextmanager
def _connect(db_path: str):
    con = sqlite3.connect(db_path)
    try:
        yield con
        con.commit()
    finally:
        con.close()
