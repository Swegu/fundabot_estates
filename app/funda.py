"""Funda koop search using the public website, while leaving pyfunda untouched.

The rental bot can keep using pyfunda. This module deliberately does not call
pyfunda's search API because the current Funda mobile-search endpoint can
return 401 when no search token is supplied, after which pyfunda falls back to
its own curl_cffi web session. The koop bot instead fetches the public
funda.nl search pages directly and parses their structured data.
"""

from __future__ import annotations

import json
import logging
import re
from html import unescape
from typing import Iterable
from urllib.parse import urlencode, urlparse

import requests
from bs4 import BeautifulSoup
from curl_cffi import requests as curl_requests

logger = logging.getLogger("funda")

BASE_URL = "https://www.funda.nl/zoeken/koop"
RESULTS_PER_PAGE = 15

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_HEADERS = {
    "User-Agent": _USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}

_CONSTRUCTION_PERIODS = (
    ("before_1906", 0, 1905),
    ("1906_to_1930", 1906, 1930),
    ("1931_to_1944", 1931, 1944),
    ("1945_to_1959", 1945, 1959),
    ("1960_to_1970", 1960, 1970),
    ("1971_to_1980", 1971, 1980),
    ("1981_to_1990", 1981, 1990),
    ("1991_to_2000", 1991, 2000),
    ("2001_to_2010", 2001, 2010),
    ("2011_to_2020", 2011, 2020),
    ("after_2020", 2021, 9999),
)


def _funda_json_array(values: Iterable[str]) -> str:
    return json.dumps(list(values), separators=(",", ":"))


def _funda_json_string(value: str) -> str:
    return json.dumps(value, separators=(",", ":"))


def _range_value(minimum, maximum) -> str | None:
    if not minimum and not maximum:
        return None
    low = str(minimum) if minimum else ""
    high = str(maximum) if maximum else ""
    return f"{low}-{high}"


def _construction_period(search: dict) -> str | None:
    minimum = int(search.get("min_year") or 0)
    maximum = int(search.get("max_year") or 0)
    if not minimum and not maximum:
        return None
    for period, period_min, period_max in _CONSTRUCTION_PERIODS:
        if minimum == period_min and maximum == period_max:
            return period
        if period == "after_2020" and minimum == period_min and maximum == 0:
            return period
    return None


def build_funda_link(search: dict) -> str:
    """Build a current Funda koop-search URL from the saved filters."""
    params: list[tuple[str, str]] = []
    cities = [
        str(city).strip().lower()
        for city in (search.get("cities") or [])
        if str(city).strip()
    ]
    radius_km = int(search.get("radius_km") or 0)

    if cities:
        if radius_km:
            if len(cities) != 1:
                raise ValueError("Funda radius links require exactly one location")
            selected_areas = [f"{cities[0]},+{radius_km}km"]
        else:
            selected_areas = cities
        params.append(("selected_area", _funda_json_array(selected_areas)))

    for key, minimum_key, maximum_key in (
        ("price", "min_price", "max_price"),
        ("floor_area", "min_sqm", "max_sqm"),
        ("rooms", "min_rooms", "max_rooms"),
        ("bedrooms", "min_bedrooms", "max_bedrooms"),
    ):
        value = _range_value(search.get(minimum_key), search.get(maximum_key))
        if value:
            params.append((key, _funda_json_string(value)))

    object_types = [
        str(value).strip().lower()
        for value in (search.get("object_types") or [])
        if str(value).strip()
    ]
    if object_types:
        params.append(("object_type", _funda_json_array(object_types)))

    energy_labels = [
        str(value).strip().upper()
        for value in (search.get("energy_labels") or [])
        if str(value).strip()
    ]
    if energy_labels:
        params.append(("energy_label", _funda_json_array(energy_labels)))

    construction_period = _construction_period(search)
    if construction_period:
        params.append(("construction_period", _funda_json_array([construction_period])))

    query = urlencode(params)
    return f"{BASE_URL}?{query}" if query else BASE_URL


class FundaFetchError(RuntimeError):
    pass


def _looks_blocked(html: str, status_code: int) -> bool:
    sample = html[:200_000].lower()
    return (
        status_code in (401, 403, 429)
        or "access denied" in sample
        or "bm_sc" in sample
        or "bm-verify" in sample
        or "akamai" in sample and "bot" in sample
    )


def _fetch(url: str, timeout: int = 30) -> str:
    """Fetch a Funda page, preferring normal HTTP/1.1 and then curl impersonation."""
    last_error: Exception | None = None

    try:
        with requests.Session() as session:
            session.headers.update(_HEADERS)
            response = session.get(url, timeout=timeout, allow_redirects=True)
            if response.ok and not _looks_blocked(response.text, response.status_code):
                logger.info("Funda HTTP GET %s -> %s", response.url, response.status_code)
                return response.text
            last_error = FundaFetchError(
                f"Funda returned {response.status_code} or a bot challenge for {url}"
            )
    except Exception as exc:
        last_error = exc

    # The existing project already carries curl_cffi because pyfunda depends on
    # the same stack. Force HTTP/1.1 explicitly; HTTP/2 stream reset (curl 92)
    # was the failure seen in the old pyfunda fallback path.
    try:
        with curl_requests.Session(impersonate="chrome124") as session:
            session.headers.update(_HEADERS)
            response = session.get(
                url,
                timeout=timeout,
                allow_redirects=True,
                http_version="v1",
            )
            if response.ok and not _looks_blocked(response.text, response.status_code):
                logger.info("Funda curl HTTP/1.1 GET %s -> %s", response.url, response.status_code)
                return response.text
            last_error = FundaFetchError(
                f"Funda curl fallback returned {response.status_code} or a bot challenge for {url}"
            )
    except Exception as exc:
        last_error = exc

    raise FundaFetchError(f"Could not fetch Funda page: {url}: {last_error}") from last_error


def _json_ld_blocks(html: str) -> list[object]:
    soup = BeautifulSoup(html, "html.parser")
    blocks: list[object] = []
    for script in soup.select('script[type="application/ld+json"]'):
        raw = script.string or script.get_text()
        raw = unescape(raw).strip()
        if not raw:
            continue
        try:
            blocks.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return blocks


def _result_urls(html: str) -> list[str]:
    """Extract the 15 result URLs from Funda's result-list JSON-LD."""
    soup = BeautifulSoup(html, "html.parser")
    candidates: list[str] = []

    metadata = soup.select_one('script[data-hid="result-list-metadata"]')
    if metadata:
        raw = unescape(metadata.string or metadata.get_text()).strip()
        try:
            payload = json.loads(raw)
            candidates.extend(
                str(item.get("url"))
                for item in payload.get("itemListElement", [])
                if isinstance(item, dict) and item.get("url")
            )
        except json.JSONDecodeError:
            pass

    if not candidates:
        for block in _json_ld_blocks(html):
            if not isinstance(block, dict):
                continue
            if "ItemList" not in block.get("@type", []):
                continue
            for item in block.get("itemListElement", []):
                if isinstance(item, dict) and item.get("url"):
                    candidates.append(str(item["url"]))

    # Final fallback: stable detail-page anchor, independent of rotating Tailwind classes.
    if not candidates:
        for match in re.findall(r'href=[\"\']([^\"\']*/detail/koop/[^\"\']+)[\"\']', html, flags=re.I):
            candidates.append(match)

    seen: set[str] = set()
    result: list[str] = []
    for url in candidates:
        if url.startswith("/"):
            url = "https://www.funda.nl" + url
        if url.startswith("//"):
            url = "https:" + url
        parsed = urlparse(url)
        if parsed.netloc not in {"www.funda.nl", "funda.nl"}:
            continue
        clean = url.split("#", 1)[0]
        if "/detail/koop/" not in clean:
            continue
        if clean not in seen:
            seen.add(clean)
            result.append(clean)
    return result


def _first_product(blocks: list[object]) -> dict | None:
    for block in blocks:
        if not isinstance(block, dict):
            continue
        types = block.get("@type", [])
        if isinstance(types, str):
            types = [types]
        if "Product" in types and block.get("offers"):
            return block
    return None


def _money_value(value) -> int:
    if isinstance(value, dict):
        value = value.get("price") or value.get("value")
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value or "")
    digits = re.sub(r"[^0-9]", "", text)
    return int(digits) if digits else 0


def _extract_dl_values(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    values: dict[str, str] = {}
    for dl in soup.find_all("dl"):
        dts = dl.find_all("dt")
        dds = dl.find_all("dd")
        for dt, dd in zip(dts, dds):
            key = " ".join(dt.stripped_strings).strip()
            value = " ".join(dd.stripped_strings).strip()
            if key and value and key not in values:
                values[key] = value
    return values


def _parse_sqm(value: str | None) -> int:
    if not value:
        return -1
    match = re.search(r"([0-9][0-9. ]*)\s*m(?:²|2)", value.lower())
    if not match:
        return -1
    digits = re.sub(r"[^0-9]", "", match.group(1))
    return int(digits) if digits else -1


def _clean_detail(html: str, url: str) -> dict:
    blocks = _json_ld_blocks(html)
    product = _first_product(blocks)
    if not product:
        raise FundaFetchError(f"No Funda Product JSON-LD found for {url}")

    address = product.get("address") or {}
    street = str(address.get("streetAddress") or "").strip()
    city = str(address.get("addressLocality") or "").strip()
    price = _money_value(product.get("offers"))

    dl_values = _extract_dl_values(html)
    sqm = _parse_sqm(dl_values.get("Woonoppervlakte"))
    if sqm < 0:
        sqm = _parse_sqm(dl_values.get("Gebruiksoppervlakte wonen"))

    if not street or not city or price <= 0:
        raise FundaFetchError(f"Incomplete Funda listing data for {url}")

    return {
        "address": street,
        "city": city,
        "price": price,
        "sqm": sqm,
        "url": str(product.get("url") or url),
    }


def _extract_page(url: str, html: str) -> list[str]:
    # Funda can silently discard an invalid selected_area. Refuse to return
    # nationwide results when a user supplied a location that Funda did not keep.
    parsed = urlparse(url)
    query = parsed.query
    if "selected_area=" in query:
        soup = BeautifulSoup(html, "html.parser")
        metadata = soup.select_one('script[data-hid="result-list-metadata"]')
        if metadata:
            raw = unescape(metadata.string or metadata.get_text()).strip()
            try:
                payload = json.loads(raw)
                page_url = str(payload.get("url") or "")
                if "selected_area=" not in page_url:
                    raise FundaFetchError(
                        f"Funda dropped selected_area for search URL: {url}"
                    )
            except json.JSONDecodeError:
                logger.warning("Could not validate Funda result-list metadata for %s", url)
    return _result_urls(html)


def _search_one_location(search: dict, location: str, max_pages: int) -> list[dict]:
    local_search = dict(search)
    local_search["cities"] = [location]
    search_url = build_funda_link(local_search)
    logger.info("Funda website search: %s", search_url)

    results: list[dict] = []
    seen_urls: set[str] = set()

    for page in range(1, max_pages + 1):
        page_url = search_url
        if page > 1:
            page_url += "&" if "?" in page_url else "?"
            page_url += urlencode({"search_result": page})

        html = _fetch(page_url)
        detail_urls = _extract_page(page_url, html)
        logger.info("Funda website page=%s location=%s listings=%s", page, location, len(detail_urls))

        if not detail_urls:
            break

        for detail_url in detail_urls:
            if detail_url in seen_urls:
                continue
            seen_urls.add(detail_url)
            try:
                detail_html = _fetch(detail_url)
                listing = _clean_detail(detail_html, detail_url)
                results.append(listing)
            except Exception as exc:
                logger.warning("Skipping Funda listing %s: %s", detail_url, exc)

        if len(detail_urls) < RESULTS_PER_PAGE:
            break

    return results


def search(search: dict, max_pages: int = 3) -> list[dict]:
    """Search live Funda koop pages and return normalized listing dictionaries."""
    locations = [
        str(city).strip().lower()
        for city in (search.get("cities") or [])
        if str(city).strip()
    ]
    if not locations:
        locations = [""]

    radius = int(search.get("radius_km") or 0)
    if radius and len(locations) != 1:
        raise ValueError("Funda radius search requires exactly one location")

    logger.info(
        "Funda search: locations=%s filters=%s transport=public-web-http1",
        locations,
        {key: value for key, value in search.items() if value not in (None, 0, [], "", False)},
    )

    all_results: list[dict] = []
    seen_urls: set[str] = set()
    for location in locations:
        for listing in _search_one_location(search, location, max_pages):
            if listing["url"] not in seen_urls:
                seen_urls.add(listing["url"])
                all_results.append(listing)

    return all_results
