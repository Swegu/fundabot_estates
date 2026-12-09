"""Funda koop search using the public website (sync and async)."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
import unicodedata
from collections.abc import Iterable
from html import unescape
from urllib.parse import urlencode, urlparse

from bs4 import BeautifulSoup
from curl_cffi import requests

logger = logging.getLogger("funda")

BASE_URL = "https://www.funda.nl/zoeken/koop"
RESULTS_PER_PAGE = 15
IMPERSONATE = os.environ.get("FUNDA_IMPERSONATE", "safari2601")
TRANSIENT_RETRIES = 2
TRANSIENT_RETRY_DELAY = 1.5
ASYNC_DETAIL_CONCURRENCY = 3

_HEADERS = {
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


def _funda_city_slug(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = value.encode("ascii", "ignore").decode("ascii").lower().strip()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def _funda_json_array(values: Iterable[str]) -> str:
    return json.dumps(list(values), separators=(",", ":"))


def _range_value(minimum, maximum) -> str | None:
    if not minimum and not maximum:
        return None
    low = str(minimum) if minimum else ""
    high = str(maximum) if maximum else ""
    return f"{low}-{high}"


def _construction_periods(search: dict) -> list[str]:
    minimum = int(search.get("min_year") or 0)
    maximum = int(search.get("max_year") or 0)
    if not minimum and not maximum:
        return []
    low = minimum or 0
    high = maximum or 9999
    if low > high:
        return []
    return [
        period
        for period, period_min, period_max in _CONSTRUCTION_PERIODS
        if period_max >= low and period_min <= high
    ]


def build_funda_link(search: dict) -> str:
    params: list[tuple[str, str]] = []
    cities = [_funda_city_slug(city) for city in (search.get("cities") or []) if str(city).strip()]
    radius_km = int(search.get("radius_km") or 0)

    if cities:
        if radius_km and len(cities) != 1:
            raise ValueError("Funda radius search requires exactly one location")
        params.append(("selected_area", "+".join(cities)))
        if radius_km:
            params.append(("radius_search", str(radius_km)))

    for key, minimum_key, maximum_key in (
        ("price", "min_price", "max_price"),
        ("floor_area", "min_sqm", "max_sqm"),
        ("rooms", "min_rooms", "max_rooms"),
        ("bedrooms", "min_bedrooms", "max_bedrooms"),
    ):
        value = _range_value(search.get(minimum_key), search.get(maximum_key))
        if value:
            params.append((key, value))

    object_types = [str(value).strip().lower() for value in (search.get("object_types") or []) if str(value).strip()]
    if object_types:
        params.append(("object_type", object_types[0] if len(object_types) == 1 else _funda_json_array(object_types)))

    energy_labels = [str(value).strip().upper() for value in (search.get("energy_labels") or []) if str(value).strip()]
    if energy_labels:
        params.append(("energy_label", energy_labels[0] if len(energy_labels) == 1 else _funda_json_array(energy_labels)))

    explicit_period = search.get("construction_period")
    if explicit_period:
        params.append(("construction_period", str(explicit_period)))
    else:
        periods = _construction_periods(search)
        if periods:
            params.append(("construction_period", periods[0] if len(periods) == 1 else _funda_json_array(periods)))

    publication_days = int(search.get("publication_days") or 0)
    if publication_days:
        params.append(("publication_date", str(publication_days)))

    query = urlencode(params)
    return BASE_URL + (f"?{query}" if query else "")


class FundaFetchError(RuntimeError):
    pass


def _looks_blocked(html: str, status_code: int) -> bool:
    sample = html[:200_000].lower()
    return (
        status_code in (401, 403, 429)
        or "access denied" in sample
        or "bm_sc" in sample
        or "bm-verify" in sample
        or ("akamai" in sample and "bot" in sample)
    )


def _prime_session(session, timeout: int) -> None:
    prime = session.get(
        "https://www.funda.nl/",
        headers={"Accept-Language": _HEADERS["Accept-Language"]},
        timeout=timeout,
    )
    if prime.status_code != 200:
        raise FundaFetchError(f"Got a non-OK status code priming the Funda session: {prime.status_code}")


async def _prime_session_async(session, timeout: int) -> None:
    prime = await session.get(
        "https://www.funda.nl/",
        headers={"Accept-Language": _HEADERS["Accept-Language"]},
        timeout=timeout,
    )
    if prime.status_code != 200:
        raise FundaFetchError(f"Got a non-OK status code priming the Funda session: {prime.status_code}")


def _fetch_with_session(session, url: str, timeout: int = 30) -> str:
    last_error = None
    for attempt in range(1, TRANSIENT_RETRIES + 1):
        try:
            response = session.get(url, headers=_HEADERS, timeout=timeout, allow_redirects=True)
            if response.ok and not _looks_blocked(response.text, response.status_code):
                logger.info("Funda curl GET %s -> %s (impersonate=%s)", response.url, response.status_code, IMPERSONATE)
                return response.text
            if _looks_blocked(response.text, response.status_code):
                raise FundaFetchError(
                    f"Funda returned HTTP {response.status_code} or a bot/challenge page for {url}"
                )
            last_error = FundaFetchError(f"Funda returned HTTP {response.status_code} for {url}")
        except FundaFetchError:
            raise
        except Exception as exc:
            last_error = exc
        if attempt < TRANSIENT_RETRIES:
            time.sleep(TRANSIENT_RETRY_DELAY * attempt)
    raise FundaFetchError(f"Funda request failed for {url}: {last_error}") from last_error


async def _fetch_with_session_async(session, url: str, timeout: int = 30) -> str:
    last_error = None
    for attempt in range(1, TRANSIENT_RETRIES + 1):
        try:
            response = await session.get(url, headers=_HEADERS, timeout=timeout, allow_redirects=True)
            if response.ok and not _looks_blocked(response.text, response.status_code):
                logger.info("Funda async GET %s -> %s (impersonate=%s)", response.url, response.status_code, IMPERSONATE)
                return response.text
            if _looks_blocked(response.text, response.status_code):
                raise FundaFetchError(
                    f"Funda returned HTTP {response.status_code} or a bot/challenge page for {url}"
                )
            last_error = FundaFetchError(f"Funda returned HTTP {response.status_code} for {url}")
        except FundaFetchError:
            raise
        except Exception as exc:
            last_error = exc
        if attempt < TRANSIENT_RETRIES:
            await asyncio.sleep(TRANSIENT_RETRY_DELAY * attempt)
    raise FundaFetchError(f"Funda request failed for {url}: {last_error}") from last_error


def _fetch(url: str, timeout: int = 30) -> str:
    with requests.Session(impersonate=IMPERSONATE) as session:
        _prime_session(session, timeout)
        return _fetch_with_session(session, url, timeout)


def _json_ld_blocks(html: str) -> list[object]:
    soup = BeautifulSoup(html, "html.parser")
    blocks: list[object] = []
    for script in soup.select('script[type="application/ld+json"]'):
        raw = unescape(script.string or script.get_text()).strip()
        if not raw:
            continue
        try:
            blocks.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    return blocks


def _clean_funda_url(url: str) -> str | None:
    if url.startswith("/"):
        url = "https://www.funda.nl" + url
    elif url.startswith("//"):
        url = "https:" + url
    parsed = urlparse(url)
    if parsed.netloc not in {"www.funda.nl", "funda.nl"}:
        return None
    clean = url.split("#", 1)[0]
    if "/detail/koop/" not in clean:
        return None
    return clean


def _result_urls(html: str) -> list[str]:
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
            if not isinstance(block, dict) or "ItemList" not in block.get("@type", []):
                continue
            for item in block.get("itemListElement", []):
                if isinstance(item, dict) and item.get("url"):
                    candidates.append(str(item["url"]))

    if not candidates:
        candidates.extend(re.findall(r'href=[\"\']([^\"\']*/detail/koop/[^\"\']+)[\"\']', html, flags=re.IGNORECASE))

    seen: set[str] = set()
    result: list[str] = []
    for url in candidates:
        clean = _clean_funda_url(url)
        if not clean or clean in seen:
            continue
        seen.add(clean)
        result.append(clean)
    return result


def _extract_cards(html: str) -> dict[str, dict]:
    """Best-effort extraction of price & status from search result cards (0 extra HTTP requests)."""
    soup = BeautifulSoup(html, "html.parser")
    cards: dict[str, dict] = {}
    for link in soup.find_all("a", href=re.compile(r"/detail/koop/", re.IGNORECASE)):
        clean = _clean_funda_url(link.get("href", ""))
        if not clean:
            continue
        norm = _normalize_url(clean)
        if norm in cards:
            continue
        container = link.find_parent(["div", "article", "li"]) or link
        text = " ".join(container.stripped_strings)
        price_match = re.search(r"€\s*([0-9][0-9.]+)", text)
        price = _money_value(price_match.group(1)) if price_match else 0
        lower = text.lower()
        status = "available"
        if "verkocht onder voorbehoud" in lower or "onder bod" in lower:
            status = "under_offer"
        elif "verkocht" in lower:
            status = "sold"
        if price > 0 or status != "available":
            cards[norm] = {"url": clean, "price": price, "status": status}
    return cards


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
    digits = re.sub(r"[^0-9]", "", str(value or ""))
    return int(digits) if digits else 0


def _extract_dl_values(html: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    values: dict[str, str] = {}
    for dl in soup.find_all("dl"):
        dts = dl.find_all("dt")
        dds = dl.find_all("dd")
        for dt, dd in zip(dts, dds, strict=False):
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


def _parse_int(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"(\d+)", value)
    return int(match.group(1)) if match else None


def _parse_rooms_and_bedrooms(value: str | None) -> tuple[int | None, int | None]:
    if not value:
        return None, None
    rooms_match = re.search(r"(\d+)\s*kamer", value.lower())
    bed_match = re.search(r"(\d+)\s*slaapkamer", value.lower())
    rooms = int(rooms_match.group(1)) if rooms_match else _parse_int(value)
    bedrooms = int(bed_match.group(1)) if bed_match else None
    return rooms, bedrooms


def _parse_energy_label(value: str | None) -> str:
    if not value:
        return ""
    match = re.search(r"(?<![A-Z0-9])(A\+{1,4}|[A-G])(?![A-Z0-9+])", value.upper())
    return match.group(1) if match else ""


def _parse_year(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"\b(1[6-9]\d{2}|20\d{2})\b", value)
    return int(match.group(1)) if match else None


def _extract_photo_url(product: dict, html: str) -> str:
    image = product.get("image")
    if isinstance(image, str) and image.startswith("http"):
        return image
    if isinstance(image, list) and image:
        first = image[0]
        if isinstance(first, str) and first.startswith("http"):
            return first
        if isinstance(first, dict) and isinstance(first.get("url"), str):
            return first["url"]
    if isinstance(image, dict) and isinstance(image.get("url"), str):
        return image["url"]
    og_match = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.IGNORECASE)
    return og_match.group(1) if og_match else ""


def _parse_status(dl_values: dict[str, str]) -> str:
    raw = (dl_values.get("Status") or "").lower()
    if "onder bod" in raw or "voorbehoud" in raw:
        return "under_offer"
    if "verkocht" in raw:
        return "sold"
    return "available"


def _extract_geo(product: dict) -> tuple[float | None, float | None]:
    geo = product.get("geo")
    if isinstance(geo, dict):
        try:
            lat = float(geo["latitude"]) if geo.get("latitude") is not None else None
            lon = float(geo["longitude"]) if geo.get("longitude") is not None else None
            return lat, lon
        except (ValueError, TypeError):
            return None, None
    return None, None


def _clean_detail(html: str, url: str) -> dict:
    product = _first_product(_json_ld_blocks(html))
    if not product:
        raise FundaFetchError(f"No Funda Product JSON-LD found for {url}")

    address = product.get("address") or {}
    street = str(address.get("streetAddress") or "").strip()
    city = str(address.get("addressLocality") or "").strip()
    postcode = str(address.get("postalCode") or "").strip()
    neighborhood = str(address.get("addressRegion") or "").strip()
    price = _money_value(product.get("offers"))

    dl_values = _extract_dl_values(html)
    sqm = _parse_sqm(dl_values.get("Woonoppervlakte"))
    if sqm < 0:
        sqm = _parse_sqm(dl_values.get("Gebruiksoppervlakte wonen"))

    rooms, bedrooms = _parse_rooms_and_bedrooms(dl_values.get("Aantal kamers"))
    energy_label = _parse_energy_label(dl_values.get("Energielabel"))
    year = _parse_year(dl_values.get("Bouwjaar"))
    photo_url = _extract_photo_url(product, html)
    lat, lon = _extract_geo(product)
    status = _parse_status(dl_values)

    if not street or not city or price <= 0:
        raise FundaFetchError(f"Incomplete Funda listing data for {url}")

    listing = {
        "address": street,
        "city": city,
        "price": price,
        "sqm": sqm,
        "url": str(product.get("url") or url),
    }
    if postcode:
        listing["postcode"] = postcode
    if neighborhood:
        listing["neighborhood"] = neighborhood
    if rooms is not None:
        listing["rooms"] = rooms
    if bedrooms is not None:
        listing["bedrooms"] = bedrooms
    if energy_label:
        listing["energy_label"] = energy_label
    if year is not None:
        listing["year"] = year
    if photo_url:
        listing["photo_url"] = photo_url
    if lat is not None and lon is not None:
        listing["lat"] = lat
        listing["lon"] = lon
    if status != "available":
        listing["status"] = status
    return listing


def _extract_page(url: str, html: str) -> list[str]:
    parsed = urlparse(url)
    if "selected_area=" in parsed.query:
        soup = BeautifulSoup(html, "html.parser")
        metadata = soup.select_one('script[data-hid="result-list-metadata"]')
        if metadata:
            raw = unescape(metadata.string or metadata.get_text()).strip()
            try:
                payload = json.loads(raw)
                page_url = str(payload.get("url") or "")
                if "selected_area=" not in page_url:
                    raise FundaFetchError(f"Funda dropped selected_area for search URL: {url}")
            except json.JSONDecodeError:
                logger.warning("Could not validate Funda result-list metadata for %s", url)
    return _result_urls(html)


def _normalize_url(url: str) -> str:
    return url.split("#", 1)[0].rstrip("/")


def _search_one_location(
    session,
    search: dict,
    location: str,
    max_pages: int,
    skip_urls: set[str] | None = None,
) -> list[dict]:
    local_search = dict(search)
    local_search["cities"] = [location]
    search_url = build_funda_link(local_search)
    logger.info("Funda website search: %s", search_url)

    results: list[dict] = []
    seen_urls: set[str] = set()
    known_urls = {_normalize_url(u) for u in (skip_urls or ())}

    for page in range(1, max_pages + 1):
        page_url = search_url
        if page > 1:
            page_url += "&" if "?" in page_url else "?"
            page_url += urlencode({"search_result": page})

        html = _fetch_with_session(session, page_url)
        detail_urls = _extract_page(page_url, html)
        skipped = 0
        fetched = 0
        if not detail_urls:
            logger.info("Funda website page=%s location=%s listings=0", page, location)
            break

        for detail_url in detail_urls:
            norm = _normalize_url(detail_url)
            if norm in seen_urls or norm in known_urls:
                skipped += 1
                continue
            seen_urls.add(norm)
            fetched += 1
            try:
                detail_html = _fetch_with_session(session, detail_url)
                results.append(_clean_detail(detail_html, detail_url))
            except Exception as exc:
                logger.warning("Skipping Funda listing %s: %s", detail_url, exc)

        logger.info(
            "Funda website page=%s location=%s listings=%s fetched=%s skipped_seen=%s",
            page,
            location,
            len(detail_urls),
            fetched,
            skipped,
        )

        if len(detail_urls) < RESULTS_PER_PAGE:
            break

    return results


def search(search: dict, max_pages: int = 3, skip_urls: Iterable[str] | None = None) -> list[dict]:
    locations = [str(city).strip().lower() for city in (search.get("cities") or []) if str(city).strip()]
    if not locations:
        locations = [""]

    radius = int(search.get("radius_km") or 0)
    if radius and len(locations) != 1:
        raise ValueError("Funda radius search requires exactly one location")

    known_urls = {_normalize_url(u) for u in (skip_urls or ())}

    logger.info(
        "Funda search: locations=%s filters=%s known_seen=%s transport=curl-cffi-%s+single-session",
        locations,
        {key: value for key, value in search.items() if value not in (None, 0, [], "", False)},
        len(known_urls),
        IMPERSONATE,
    )

    all_results: list[dict] = []
    seen_urls: set[str] = set()
    with requests.Session(impersonate=IMPERSONATE) as session:
        _prime_session(session, 30)
        for location in locations:
            for listing in _search_one_location(session, search, location, max_pages, skip_urls=known_urls):
                norm = _normalize_url(listing["url"])
                if norm not in seen_urls:
                    seen_urls.add(norm)
                    known_urls.add(norm)
                    all_results.append(listing)
    return all_results


async def _search_one_location_async(
    session,
    search_cfg: dict,
    location: str,
    max_pages: int,
    known_urls: set[str],
    sem: asyncio.Semaphore,
) -> tuple[list[dict], dict[str, dict]]:
    local_search = dict(search_cfg)
    local_search["cities"] = [location]
    search_url = build_funda_link(local_search)
    logger.info("Funda async search: %s", search_url)

    results: list[dict] = []
    cards: dict[str, dict] = {}
    seen_urls: set[str] = set()

    for page in range(1, max_pages + 1):
        page_url = search_url
        if page > 1:
            page_url += "&" if "?" in page_url else "?"
            page_url += urlencode({"search_result": page})

        html = await _fetch_with_session_async(session, page_url)
        detail_urls = _extract_page(page_url, html)
        cards.update(_extract_cards(html))

        if not detail_urls:
            break

        to_fetch: list[str] = []
        skipped = 0
        for detail_url in detail_urls:
            norm = _normalize_url(detail_url)
            if norm in seen_urls or norm in known_urls:
                skipped += 1
                continue
            seen_urls.add(norm)
            to_fetch.append(detail_url)

        async def _fetch_one(u: str) -> dict | None:
            async with sem:
                try:
                    detail_html = await _fetch_with_session_async(session, u)
                    return _clean_detail(detail_html, u)
                except Exception as exc:
                    logger.warning("Skipping Funda listing %s: %s", u, exc)
                    return None

        fetched_items = await asyncio.gather(*(_fetch_one(u) for u in to_fetch))
        results.extend(item for item in fetched_items if item is not None)

        logger.info(
            "Funda async page=%s location=%s listings=%s fetched=%s skipped_seen=%s",
            page,
            location,
            len(detail_urls),
            len(to_fetch),
            skipped,
        )

        if len(detail_urls) < RESULTS_PER_PAGE:
            break

    return results, cards


async def search_async(
    search_cfg: dict,
    max_pages: int = 3,
    skip_urls: Iterable[str] | None = None,
) -> tuple[list[dict], dict[str, dict]]:
    """Async search returning (new_listings, card_summaries_by_normalized_url)."""
    locations = [str(city).strip().lower() for city in (search_cfg.get("cities") or []) if str(city).strip()]
    if not locations:
        locations = [""]

    radius = int(search_cfg.get("radius_km") or 0)
    if radius and len(locations) != 1:
        raise ValueError("Funda radius search requires exactly one location")

    known_urls = {_normalize_url(u) for u in (skip_urls or ())}
    sem = asyncio.Semaphore(ASYNC_DETAIL_CONCURRENCY)
    all_results: list[dict] = []
    all_cards: dict[str, dict] = {}
    seen_urls: set[str] = set()

    async with requests.AsyncSession(impersonate=IMPERSONATE) as session:
        await _prime_session_async(session, 30)
        for location in locations:
            listings, cards = await _search_one_location_async(session, search_cfg, location, max_pages, known_urls, sem)
            all_cards.update(cards)
            for listing in listings:
                norm = _normalize_url(listing["url"])
                if norm not in seen_urls:
                    seen_urls.add(norm)
                    known_urls.add(norm)
                    all_results.append(listing)

    return all_results, all_cards


async def fetch_detail_async(url: str, timeout: int = 30) -> dict:
    """Fetch and parse a single Funda detail page asynchronously (used for watched favorites)."""
    async with requests.AsyncSession(impersonate=IMPERSONATE) as session:
        await _prime_session_async(session, timeout)
        html = await _fetch_with_session_async(session, url, timeout=timeout)
        return _clean_detail(html, url)
