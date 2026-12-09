import pytest

from app.config import Config


def test_from_env_defaults():
    cfg = Config.from_env({"TELEGRAM_BOT_TOKEN": "test-token"})
    assert cfg.TELEGRAM_BOT_TOKEN == "test-token"
    assert cfg.DB_PATH == "/data/funda-koop.sqlite3"
    assert cfg.POLL_INTERVAL_SECONDS == 600
    assert cfg.NOTIFY_ON_FIRST_RUN is False
    assert cfg.MAX_SEARCH_PAGES == 2
    assert cfg.TEST_MODE is False
    assert cfg.FUNDA_BACKOFF_BASE_SECONDS == 60
    assert cfg.FUNDA_BACKOFF_MAX_SECONDS == 1800


def test_from_env_custom_values():
    cfg = Config.from_env({
        "TELEGRAM_BOT_TOKEN": "  tok123  ",
        "DB_PATH": "/tmp/custom.sqlite3",
        "POLL_INTERVAL_SECONDS": "120",
        "NOTIFY_ON_FIRST_RUN": "true",
        "MAX_SEARCH_PAGES": "4",
        "TEST_MODE": "TRUE",
        "FUNDA_BACKOFF_BASE_SECONDS": "30",
        "FUNDA_BACKOFF_MAX_SECONDS": "600",
    })
    assert cfg.TELEGRAM_BOT_TOKEN == "tok123"
    assert cfg.DB_PATH == "/tmp/custom.sqlite3"
    assert cfg.POLL_INTERVAL_SECONDS == 120
    assert cfg.NOTIFY_ON_FIRST_RUN is True
    assert cfg.MAX_SEARCH_PAGES == 4
    assert cfg.TEST_MODE is True
    assert cfg.FUNDA_BACKOFF_BASE_SECONDS == 30
    assert cfg.FUNDA_BACKOFF_MAX_SECONDS == 600


def test_from_env_missing_token_raises():
    with pytest.raises(ValueError, match="TELEGRAM_BOT_TOKEN"):
        Config.from_env({})


@pytest.mark.parametrize(
    "overrides",
    [
        {"POLL_INTERVAL_SECONDS": "0"},
        {"MAX_SEARCH_PAGES": "0"},
        {"FUNDA_BACKOFF_BASE_SECONDS": "0"},
        {"FUNDA_BACKOFF_BASE_SECONDS": "300", "FUNDA_BACKOFF_MAX_SECONDS": "60"},
    ],
)
def test_from_env_invalid_bounds(overrides):
    env = {"TELEGRAM_BOT_TOKEN": "tok", **overrides}
    with pytest.raises(ValueError):
        Config.from_env(env)
