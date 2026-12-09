from __future__ import annotations

TEST_LISTINGS = [
    {
        "id": "A",
        "address": "Teststraat 1",
        "city": "rotterdam",
        "price": 350000,
        "sqm": 95,
        "rooms": 4,
        "bedrooms": 3,
        "year": 2005,
        "object_type": "house",
        "energy_label": "A",
    },
    {
        "id": "B",
        "address": "Teststraat 2",
        "city": "rotterdam",
        "price": 550000,
        "sqm": 110,
        "rooms": 4,
        "bedrooms": 3,
        "year": 2015,
        "object_type": "house",
        "energy_label": "A",
    },
    {
        "id": "C",
        "address": "Teststraat 3",
        "city": "rotterdam",
        "price": 375000,
        "sqm": 70,
        "rooms": 3,
        "bedrooms": 2,
        "year": 1998,
        "object_type": "house",
        "energy_label": "C",
    },
    {
        "id": "D",
        "address": "Teststraat 4",
        "city": "utrecht",
        "price": 400000,
        "sqm": 100,
        "rooms": 4,
        "bedrooms": 3,
        "year": 2010,
        "object_type": "house",
        "energy_label": "B",
    },
    {
        "id": "E",
        "address": "Teststraat 5",
        "city": "rotterdam",
        "price": 425000,
        "sqm": 105,
        "rooms": 5,
        "bedrooms": 4,
        "year": 2020,
        "object_type": "apartment",
        "energy_label": "B",
    },
]


def listing_for_notification(item: dict) -> dict:
    return {
        "address": item["address"],
        "city": item["city"].title(),
        "price": item["price"],
        "sqm": item["sqm"],
        "rooms": item["rooms"],
        "bedrooms": item["bedrooms"],
        "energy_label": item["energy_label"],
        "year": item["year"],
        "url": f"https://www.funda.nl/detail/test-listing-{item['id'].lower()}/",
    }


def _between(value: int, minimum: int, maximum: int) -> bool:
    return (not minimum or value >= minimum) and (not maximum or value <= maximum)


def matches_search(item: dict, search: dict) -> bool:
    cities = {x.lower() for x in search.get("cities", [])}
    if cities and item["city"].lower() not in cities:
        return False

    if not _between(item["price"], search.get("min_price", 0), search.get("max_price", 0)):
        return False
    if not _between(item["sqm"], search.get("min_sqm", 0), search.get("max_sqm", 0)):
        return False
    if not _between(item["rooms"], search.get("min_rooms", 0), search.get("max_rooms", 0)):
        return False
    if not _between(item["bedrooms"], search.get("min_bedrooms", 0), search.get("max_bedrooms", 0)):
        return False
    if not _between(item["year"], search.get("min_year", 0), search.get("max_year", 0)):
        return False

    object_types = {x.lower() for x in search.get("object_types", [])}
    if object_types and item["object_type"].lower() not in object_types:
        return False

    energy_labels = {x.upper() for x in search.get("energy_labels", [])}
    return not (energy_labels and item["energy_label"].upper() not in energy_labels)
