import sqlite3

from app import db


def test_init_creates_parent_dir_and_enables_wal(tmp_path):
    db_path = str(tmp_path / "nested" / "funda.sqlite3")
    db.init(db_path)

    with sqlite3.connect(db_path) as con:
        mode = con.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode.lower() == "wal"


def test_save_get_and_active_searches(tmp_path):
    db_path = str(tmp_path / "funda.sqlite3")
    db.init(db_path)

    search = {
        "language": "nl",
        "min_price": 300000,
        "max_price": 500000,
        "min_sqm": 80,
        "max_sqm": 150,
        "min_rooms": 3,
        "max_rooms": 6,
        "min_bedrooms": 2,
        "max_bedrooms": 4,
        "min_year": 1990,
        "max_year": 2026,
        "radius_km": 10,
        "cities": ["Rotterdam", "Utrecht"],
        "object_types": ["House"],
        "energy_labels": ["A", "B"],
        "publication_days": 3,
        "active": True,
    }
    db.save_search(db_path, "101", search)
    db.save_search(db_path, "202", {**search, "active": False})

    loaded = db.get_search(db_path, "101")
    assert loaded is not None
    assert loaded["chat_id"] == "101"
    assert loaded["language"] == "nl"
    assert loaded["cities"] == ["rotterdam", "utrecht"]
    assert loaded["publication_days"] == 3
    assert loaded["active"] is True

    active = db.get_active_searches(db_path)
    assert [s["chat_id"] for s in active] == ["101"]


def test_seen_listing_and_per_chat_tracking(tmp_path):
    db_path = str(tmp_path / "funda.sqlite3")
    db.init(db_path)

    url = "https://www.funda.nl/detail/koop/rotterdam/huis-1/"
    listing = {"url": url, "address": "Coolsingel 1", "city": "Rotterdam", "price": 400000, "sqm": 100}

    assert db.is_seeded(db_path) is False
    assert db.is_search_seeded(db_path, "101") is False
    assert db.is_new(db_path, url) is True
    assert db.is_new_for_search(db_path, "101", url) is True

    db.mark_seen(db_path, listing)
    db.mark_search_seen(db_path, "101", url)

    assert db.is_seeded(db_path) is True
    assert db.is_search_seeded(db_path, "101") is True
    assert db.is_search_seeded(db_path, "202") is False
    assert db.is_new(db_path, url) is False
    assert db.is_new_for_search(db_path, "101", url) is False
    assert db.is_new_for_search(db_path, "202", url) is True
    assert db.get_seen_urls_for_search(db_path, "101") == {url}
    assert db.get_seen_urls_for_search(db_path, "202") == set()
