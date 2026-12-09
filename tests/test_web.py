import base64

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.config import Config  # noqa: E402
from app.web import create_web_app  # noqa: E402


def _basic_header(password: str, user: str = "admin") -> dict[str, str]:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def test_web_auth_enforced_when_password_set(tmp_path):
    db_path = str(tmp_path / "funda.sqlite3")
    db.init(db_path)
    cfg = Config(TELEGRAM_BOT_TOKEN="tok", DB_PATH=db_path, WEB_PORT=8080, WEB_PASSWORD="secret")
    client = TestClient(create_web_app(cfg))

    assert client.get("/api/health").status_code == 401
    assert client.get("/api/health", headers=_basic_header("wrong")).status_code == 401
    ok = client.get("/api/health", headers=_basic_header("secret"))
    assert ok.status_code == 200
    assert ok.json()["status"] == "ok"


def test_web_two_way_search_crud_and_listing_actions(tmp_path):
    db_path = str(tmp_path / "funda.sqlite3")
    db.init(db_path)
    cfg = Config(TELEGRAM_BOT_TOKEN="tok", DB_PATH=db_path, WEB_PORT=8080)
    client = TestClient(create_web_app(cfg))

    # Dashboard HTML loads
    page = client.get("/")
    assert page.status_code == 200
    assert "Funda Koop Bot" in page.text

    # Create search via API
    created = client.post(
        "/api/searches",
        json={
            "chat_id": "101",
            "name": "Rotterdam Apt",
            "language": "en",
            "cities": ["Rotterdam"],
            "min_price": 300000,
            "max_price": 450000,
            "delivery_mode": "digest",
            "active": True,
        },
    )
    assert created.status_code == 201
    sid = created.json()["id"]
    assert created.json()["name"] == "Rotterdam Apt"

    # Update search via API
    updated = client.put(
        f"/api/searches/{sid}",
        json={
            "name": "Rotterdam Updated",
            "cities": ["Rotterdam", "Delft"],
            "max_price": 500000,
            "active": False,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Rotterdam Updated"
    assert updated.json()["cities"] == ["rotterdam", "delft"]
    assert updated.json()["active"] is False

    # Seed listing + price drop, then inspect & watch via API
    url = "https://www.funda.nl/detail/koop/rotterdam/huis-1/"
    db.upsert_listing(db_path, {"url": url, "address": "Coolsingel 1", "city": "Rotterdam", "price": 450000, "sqm": 95})
    db.upsert_listing(db_path, {"url": url, "address": "Coolsingel 1", "city": "Rotterdam", "price": 420000, "sqm": 95})
    h = db.url_hash(url)

    hist = client.get(f"/api/listings/{h}/history")
    assert hist.status_code == 200
    assert [entry["price"] for entry in hist.json()["history"]] == [450000, 420000]

    w = client.post(f"/api/listings/{h}/watch", json={"chat_id": "101", "value": True})
    assert w.status_code == 200
    assert w.json() == {"watched": True, "muted": False}

    watched_list = client.get("/api/listings", params={"chat_id": "101", "watched_only": "true"})
    assert len(watched_list.json()) == 1
    assert watched_list.json()[0]["watched"] is True

    # Delete search
    deleted = client.delete(f"/api/searches/{sid}")
    assert deleted.status_code == 200
    assert client.get("/api/searches").json() == []
