import requests


MESSAGES = {
    "en": {
        "startup": "🤖 Funda bot started. Monitoring is active.",
        "test_mode": "🧪 Test mode is active. Live Funda polling is disabled.",
        "search_error": "⚠️ Funda search error\n{error}\nRetrying in {delay}.",
        "recovered": "✅ Funda search recovered. Monitoring has resumed.",
    },
    "nl": {
        "startup": "🤖 Funda-bot gestart. Monitoring is actief.",
        "test_mode": "🧪 Testmodus is actief. Live Funda-monitoring is uitgeschakeld.",
        "search_error": "⚠️ Funda-zoekfout\n{error}\nNieuwe poging over {delay}.",
        "recovered": "✅ Funda-zoekopdracht hersteld. Monitoring is hervat.",
    },
}


def send(cfg, chat_id, language, event, **kwargs) -> bool:
    if language not in MESSAGES or not chat_id:
        return False
    text = MESSAGES[language][event].format(**kwargs)
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{cfg.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
            timeout=15,
        )
        return response.ok
    except requests.RequestException:
        return False
