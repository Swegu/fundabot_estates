from app.test_data import TEST_LISTINGS, listing_for_notification, matches_search


def test_matches_search_filters_all_fields():
    search = {
        "cities": ["rotterdam"],
        "min_price": 300000,
        "max_price": 450000,
        "min_sqm": 80,
        "max_sqm": 120,
        "min_rooms": 4,
        "max_rooms": 5,
        "min_bedrooms": 3,
        "max_bedrooms": 4,
        "min_year": 2000,
        "max_year": 2025,
        "object_types": ["house"],
        "energy_labels": ["A", "B"],
    }
    matched_ids = [item["id"] for item in TEST_LISTINGS if matches_search(item, search)]
    assert matched_ids == ["A"]


def test_listing_for_notification_format():
    item = TEST_LISTINGS[0]
    formatted = listing_for_notification(item)
    assert formatted == {
        "address": "Teststraat 1",
        "city": "Rotterdam",
        "price": 350000,
        "sqm": 95,
        "rooms": 4,
        "bedrooms": 3,
        "energy_label": "A",
        "year": 2005,
        "url": "https://www.funda.nl/detail/test-listing-a/",
    }
