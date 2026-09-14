import json
import logging

import requests

logger = logging.getLogger("funda")


def fetch(cfg) -> requests.Response:
    r = requests.request(
        cfg.QUERY_METHOD,
        cfg.QUERY_URL,
        headers=cfg.HEADERS,
        json=cfg.POST_DATA if cfg.QUERY_METHOD == "POST" else None,
        timeout=30,
    )
    r.raise_for_status()
    return r


def parse(r: requests.Response) -> list[dict]:
    """
    Parses Funda's search-service _msearch response for koop (buy) listings.

    This mirrors the shape of the rental parser in the original Hestia project
    (address / price / object_detail_page_relative_url live under `_source`),
    but reads `price.selling_price` instead of `price.rent_price`. Funda's
    exact field names can drift, so if `selling_price` isn't present this
    logs the raw `price` object once per run so you can see the real field
    name and fix the one line below.
    """
    response = json.loads(r.content)["responses"][0]
    if "hits" not in response:
        status = response.get("status")
        error = response.get("error", response)
        raise ValueError(f"Funda returned no hits (status={status}): {json.dumps(error)[:1000]}")

    listings = []
    logged_unknown_price_shape = False

    for res in response["hits"]["hits"]:
        source = res["_source"]
        address = source.get("address", {})

        if "house_number" not in address:
            continue

        price_field = source.get("price", {})
        selling_price = price_field.get("selling_price")
        if not selling_price:
            if not logged_unknown_price_shape:
                logger.warning("No 'selling_price' in price object, got: %s", price_field)
                logged_unknown_price_shape = True
            continue

        street = f"{address['street_name']} {address['house_number']}"
        if "house_number_suffix" in address:
            suffix = address["house_number_suffix"]
            street += suffix if ("-" in suffix or "+" in suffix) else f" {suffix}"

        sqm = -1
        floor_area = source.get("floor_area")
        if isinstance(floor_area, list) and floor_area:
            try:
                if float(floor_area[0]) > 0:
                    sqm = int(floor_area[0])
            except (TypeError, ValueError):
                pass

        listings.append(
            {
                "address": street,
                "city": address.get("city", ""),
                "price": int(selling_price[0]),
                "sqm": sqm,
                "url": "https://funda.nl" + source["object_detail_page_relative_url"],
            }
        )

    return listings


def passes_filters(cfg, listing: dict) -> bool:
    if cfg.MIN_PRICE and listing["price"] < cfg.MIN_PRICE:
        return False
    if cfg.MAX_PRICE and listing["price"] > cfg.MAX_PRICE:
        return False
    if cfg.MIN_SQM and listing["sqm"] != -1 and listing["sqm"] < cfg.MIN_SQM:
        return False
    if cfg.CITIES and listing["city"].lower() not in cfg.CITIES:
        return False
    return True
