import pytest

pytest.importorskip("requests")
pytest.importorskip("telegram")
pytest.importorskip("bs4")
pytest.importorskip("curl_cffi")

from app import db, notifier, runner_main  # noqa: E402
from app.config import Config  # noqa: E402


def test_search_state_exponential_backoff_and_reset():
    state = runner_main.SearchState()
    assert state.schedule_failure(100.0, base_seconds=60, max_seconds=300) == 60
    assert state.schedule_failure(160.0, base_seconds=60, max_seconds=300) == 120
    assert state.schedule_failure(280.0, base_seconds=60, max_seconds=300) == 240
    assert state.schedule_failure(520.0, base_seconds=60, max_seconds=300) == 300

    state.schedule_success(900.0, interval=600)
    assert state.failures == 0
    assert state.next_run == 1500.0


def test_format_delay():
    assert runner_main._format_delay(45) == "45 seconds"
    assert runner_main._format_delay(300) == "5 minutes"
    assert runner_main._format_delay(7200) == "2 hours"


def test_quiet_hours_daytime_and_overnight():
    from datetime import UTC, datetime

    overnight = {"quiet_start": "22:30", "quiet_end": "07:30"}
    assert runner_main.is_in_quiet_hours(overnight, datetime(2026, 1, 1, 23, 0, tzinfo=UTC)) is True
    assert runner_main.is_in_quiet_hours(overnight, datetime(2026, 1, 1, 6, 45, tzinfo=UTC)) is True
    assert runner_main.is_in_quiet_hours(overnight, datetime(2026, 1, 1, 12, 0, tzinfo=UTC)) is False

    daytime = {"quiet_start": "09:00", "quiet_end": "17:00"}
    assert runner_main.is_in_quiet_hours(daytime, datetime(2026, 1, 1, 10, 0, tzinfo=UTC)) is True
    assert runner_main.is_in_quiet_hours(daytime, datetime(2026, 1, 1, 18, 0, tzinfo=UTC)) is False


def test_process_listings_leaves_failed_notification_unseen(tmp_path, monkeypatch):
    db_path = str(tmp_path / "funda.sqlite3")
    db.init(db_path)
    cfg = Config(TELEGRAM_BOT_TOKEN="tok", DB_PATH=db_path)
    search = {"chat_id": "101", "language": "en"}
    listing = {
        "url": "https://www.funda.nl/detail/koop/rotterdam/huis-1/",
        "address": "Coolsingel 1",
        "city": "Rotterdam",
        "price": 400000,
        "sqm": 90,
    }

    def fail_send(*_args, **_kwargs):
        raise RuntimeError("telegram timeout")

    monkeypatch.setattr(notifier, "send", fail_send)
    runner_main._process_listings(cfg, search, [listing], chat_seeded=True)
    assert db.is_new_for_search(db_path, "101", listing["url"]) is True

    sent = []
    monkeypatch.setattr(notifier, "send", lambda *_a, **_kw: sent.append(True))
    runner_main._process_listings(cfg, search, [listing], chat_seeded=True)
    assert len(sent) == 1
    assert db.is_new_for_search(db_path, "101", listing["url"]) is False
