from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass


def _parse_chat_ids(raw: str) -> frozenset[str]:
    return frozenset(part.strip() for part in raw.replace(" ", ",").split(",") if part.strip())


@dataclass(frozen=True)
class Config:
    # Telegram
    TELEGRAM_BOT_TOKEN: str
    ALLOWED_CHAT_IDS: frozenset[str] = frozenset()

    # Runtime
    DB_PATH: str = "/data/funda-koop.sqlite3"
    POLL_INTERVAL_SECONDS: int = 600
    FAVORITES_CHECK_INTERVAL_SECONDS: int = 21600
    NOTIFY_ON_FIRST_RUN: bool = False
    MAX_SEARCH_PAGES: int = 2
    TEST_MODE: bool = False

    # Funda failure backoff
    FUNDA_BACKOFF_BASE_SECONDS: int = 60
    FUNDA_BACKOFF_MAX_SECONDS: int = 1800

    # Embedded Web Dashboard (opt-in when WEB_PORT > 0)
    WEB_HOST: str = "0.0.0.0"
    WEB_PORT: int = 0
    WEB_PASSWORD: str = ""

    def is_chat_allowed(self, chat_id: int | str) -> bool:
        return not self.ALLOWED_CHAT_IDS or str(chat_id) in self.ALLOWED_CHAT_IDS

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Config:
        source = os.environ if env is None else env
        token = (source.get("TELEGRAM_BOT_TOKEN") or "").strip()
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN environment variable is required")

        poll_interval = int(source.get("POLL_INTERVAL_SECONDS", "600"))
        fav_interval = int(source.get("FAVORITES_CHECK_INTERVAL_SECONDS", "21600"))
        max_pages = int(source.get("MAX_SEARCH_PAGES", "2"))
        backoff_base = int(source.get("FUNDA_BACKOFF_BASE_SECONDS", "60"))
        backoff_max = int(source.get("FUNDA_BACKOFF_MAX_SECONDS", "1800"))
        web_port = int(source.get("WEB_PORT", "0"))

        if poll_interval < 1:
            raise ValueError("POLL_INTERVAL_SECONDS must be >= 1")
        if fav_interval < 60:
            raise ValueError("FAVORITES_CHECK_INTERVAL_SECONDS must be >= 60")
        if max_pages < 1:
            raise ValueError("MAX_SEARCH_PAGES must be >= 1")
        if backoff_base < 1 or backoff_max < backoff_base:
            raise ValueError("FUNDA_BACKOFF_BASE_SECONDS must be >= 1 and <= FUNDA_BACKOFF_MAX_SECONDS")
        if web_port < 0 or web_port > 65535:
            raise ValueError("WEB_PORT must be between 0 and 65535")

        return cls(
            TELEGRAM_BOT_TOKEN=token,
            ALLOWED_CHAT_IDS=_parse_chat_ids(source.get("ALLOWED_CHAT_IDS", "")),
            DB_PATH=source.get("DB_PATH", "/data/funda-koop.sqlite3"),
            POLL_INTERVAL_SECONDS=poll_interval,
            FAVORITES_CHECK_INTERVAL_SECONDS=fav_interval,
            NOTIFY_ON_FIRST_RUN=source.get("NOTIFY_ON_FIRST_RUN", "false").lower() == "true",
            MAX_SEARCH_PAGES=max_pages,
            TEST_MODE=source.get("TEST_MODE", "false").lower() == "true",
            FUNDA_BACKOFF_BASE_SECONDS=backoff_base,
            FUNDA_BACKOFF_MAX_SECONDS=backoff_max,
            WEB_HOST=source.get("WEB_HOST", "0.0.0.0"),
            WEB_PORT=web_port,
            WEB_PASSWORD=source.get("WEB_PASSWORD", ""),
        )
