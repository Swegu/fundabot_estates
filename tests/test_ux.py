import pytest


def test_parse_number_and_range_shorthand():
    bot = pytest.importorskip("app.bot")
    s = bot.default_search("1", "en")

    assert bot.parse_number("300k") == 300000
    assert bot.parse_number("325.5K") == 325500
    assert bot.parse_number("€450.000") == 450000
    assert bot.parse_number("0") == 0
    assert bot.parse_range(["300k", "500k"], "price", s) == (300000, 500000)
    assert bot.parse_range(["300.000", "0"], "price", s) == (300000, 0)

    with pytest.raises(ValueError):
        bot.parse_range(["500k", "300k"], "price", s)


def test_notifier_format_listing_rich_and_minimal():
    notifier = pytest.importorskip("app.notifier")

    rich = notifier.format_listing(
        {
            "address": "Coolsingel 10",
            "city": "Rotterdam",
            "price": 420000,
            "sqm": 100,
            "rooms": 4,
            "bedrooms": 3,
            "energy_label": "A+",
            "year": 2015,
            "url": "https://www.funda.nl/detail/koop/rotterdam/huis-1/",
        },
        language="en",
    )
    assert "€420.000 (€4.200/m²)" in rich
    assert "📐 100 m²" in rich
    assert "🚪 4 rooms (3 bed)" in rich
    assert "⚡ A+" in rich
    assert "🏗 2015" in rich

    minimal = notifier.format_listing(
        {
            "address": "Damrak 1",
            "city": "Amsterdam",
            "price": 500000,
            "sqm": -1,
            "url": "https://www.funda.nl/detail/koop/amsterdam/huis-2/",
        },
        language="nl",
        include_header=False,
    )
    assert "Nieuwe Funda woning" not in minimal
    assert "📐 m² onbekend" in minimal
    assert "/m²" not in minimal
