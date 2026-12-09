from app.config import Config


def test_allowlist_empty_allows_all_chats():
    cfg = Config.from_env({"TELEGRAM_BOT_TOKEN": "tok"})
    assert not cfg.ALLOWED_CHAT_IDS
    assert cfg.is_chat_allowed("12345") is True
    assert cfg.is_chat_allowed(99999) is True


def test_allowlist_restricts_chats():
    cfg = Config.from_env({
        "TELEGRAM_BOT_TOKEN": "tok",
        "ALLOWED_CHAT_IDS": " 111, 222 , 333 ",
    })
    assert set(cfg.ALLOWED_CHAT_IDS) == {"111", "222", "333"}
    assert cfg.is_chat_allowed(111) is True
    assert cfg.is_chat_allowed("222") is True
    assert cfg.is_chat_allowed("444") is False
