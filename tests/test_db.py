import sqlite3

from app import db


def test_init_creates_parent_dir_and_enables_wal(tmp_path):
    db_path = str(tmp_path / "nested" / "funda.sqlite3")
    db.init(db_path)

    with sqlite3.connect(db_path) as con:
        mode = con.execute("PRAGMA journal_mode").fetchone()[0]
        version = con.execute("PRAGMA user_version").fetchone()[0]
    assert mode.lower() == "wal"
    assert version == db.SCHEMA_VERSION


def test_v1_to_v2_migration_preserves_searches_and_seen(tmp_path):
    db_path = str(tmp_path / "legacy_v1.sqlite3")
    with sqlite3.connect(db_path) as con:
        con.execute("""CREATE TABLE seen_listings (
            url TEXT PRIMARY KEY, address TEXT, city TEXT, price INTEGER, sqm INTEGER, first_seen TEXT)""")
        con.execute("""CREATE TABLE search_seen (
            chat_id TEXT NOT NULL, url TEXT NOT NULL, seen_at TEXT NOT NULL,
            PRIMARY KEY (chat_id, url))""")
        con.execute("""CREATE TABLE searches (
            chat_id TEXT PRIMARY KEY, language TEXT NOT NULL DEFAULT '',
            min_price INTEGER NOT NULL DEFAULT 0, max_price INTEGER NOT NULL DEFAULT 0,
            min_sqm INTEGER NOT NULL DEFAULT 0, cities TEXT NOT NULL DEFAULT '',
            active INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL DEFAULT '')""")
        con.execute(
            "INSERT INTO searches (chat_id, language, min_price, max_price, cities, active, updated_at) "
            "VALUES ('101', 'nl', 300000, 500000, 'rotterdam', 1, '2026-01-01T00:00:00Z')"
        )
        con.execute(
            "INSERT INTO seen_listings (url, address, city, price, sqm, first_seen) "
            "VALUES ('https://www.funda.nl/detail/koop/rotterdam/huis-1/', 'Coolsingel 1', 'Rotterdam', 400000, 95, '2026-01-01T00:00:00Z')"
        )
        con.execute(
            "INSERT INTO search_seen (chat_id, url, seen_at) "
            "VALUES ('101', 'https://www.funda.nl/detail/koop/rotterdam/huis-1/', '2026-01-01T00:00:00Z')"
        )

    db.init(db_path)

    chat = db.get_chat(db_path, "101")
    assert chat is not None
    assert chat["language"] == "nl"
    assert chat["active_search_id"] is not None

    migrated = db.get_search(db_path, "101")
    assert migrated is not None
    assert migrated["name"] == "Default"
    assert migrated["min_price"] == 300000
    assert migrated["cities"] == ["rotterdam"]
    assert migrated["active"] is True

    seen = db.get_seen_urls_for_search(db_path, "101", search_id=migrated["id"])
    assert seen == {"https://www.funda.nl/detail/koop/rotterdam/huis-1/"}

    history = db.get_price_history(db_path, "https://www.funda.nl/detail/koop/rotterdam/huis-1/")
    assert len(history) == 1
    assert history[0]["price"] == 400000


def test_multi_search_crud_and_switching(tmp_path):
    db_path = str(tmp_path / "funda.sqlite3")
    db.init(db_path)

    s1 = db.create_search(db_path, "101", {"name": "Rotterdam Apt", "language": "en", "cities": ["Rotterdam"], "active": True})
    s2 = db.create_search(db_path, "101", {"name": "Utrecht House", "cities": ["Utrecht"], "active": False})

    assert db.get_search(db_path, "101")["id"] == s2["id"]
    assert [s["name"] for s in db.list_searches(db_path, "101")] == ["Rotterdam Apt", "Utrecht House"]

    db.set_active_search_for_chat(db_path, "101", s1["id"])
    assert db.get_search(db_path, "101")["id"] == s1["id"]

    active = db.get_active_searches(db_path)
    assert [s["id"] for s in active] == [s1["id"]]

    db.delete_search(db_path, s1["id"])
    assert [s["id"] for s in db.list_searches(db_path, "101")] == [s2["id"]]
    assert db.get_search(db_path, "101")["id"] == s2["id"]


def test_price_history_watch_mute_and_state(tmp_path):
    db_path = str(tmp_path / "funda.sqlite3")
    db.init(db_path)

    url = "https://www.funda.nl/detail/koop/rotterdam/huis-1/"
    first = db.upsert_listing(
        db_path,
        {"url": url, "address": "Coolsingel 1", "city": "Rotterdam", "price": 450000, "sqm": 100},
    )
    assert first["price_changed"] is False

    dropped = db.upsert_listing(
        db_path,
        {"url": url, "address": "Coolsingel 1", "city": "Rotterdam", "price": 425000, "sqm": 100},
    )
    assert dropped["price_changed"] is True
    assert dropped["previous_price"] == 450000

    history = db.get_price_history(db_path, url)
    assert [h["price"] for h in history] == [450000, 425000]

    flags = db.set_user_listing_flag(db_path, "101", url, watched=True)
    assert flags == {"watched": True, "muted": False}
    assert len(db.get_watched_listings(db_path, "101")) == 1

    flags = db.set_user_listing_flag(db_path, "101", url, muted=True)
    assert flags == {"watched": False, "muted": True}
    assert len(db.get_watched_listings(db_path, "101")) == 0

    s = db.create_search(db_path, "101", {"name": "Main", "language": "en", "active": True})
    db.save_search_state(
        db_path,
        s["id"],
        failures=2,
        next_run_at="2026-01-01T12:00:00+00:00",
        last_success_at=None,
        last_error="blocked",
        last_result_count=0,
        was_failing=True,
    )
    state = db.get_search_state(db_path, s["id"])
    assert state["failures"] == 2
    assert state["was_failing"] is True
    assert state["last_error"] == "blocked"
