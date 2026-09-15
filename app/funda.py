import logging

from curl_cffi import requests as curl_requests
import funda._transport as funda_transport
from funda.constants import FINGERPRINT_POOL
from funda import Funda

logger = logging.getLogger("funda")

# Keep curl impersonation for the Funda web-search fallback because Funda's
# internal search API currently returns 401 without a search token. Force both
# transport requests and the separate web_session used by pyfunda's fallback
# to HTTP/1.1. The latter was the path producing curl error 92 in the logs.
_CURL_FINGERPRINTS = tuple(
    fingerprint
    for fingerprint in FINGERPRINT_POOL
    if fingerprint.kind == "curl_impersonate"
)

funda_transport.FINGERPRINT_POOL = _CURL_FINGERPRINTS
funda_transport._FundaTransport._cached_fingerprint_index = None


_ORIGINAL_SENDER = funda_transport._FundaTransport._sender


def _sender_http1(self, method, fingerprint, *, profile):
    send, kwargs = _ORIGINAL_SENDER(self, method, fingerprint, profile=profile)
    if fingerprint.kind == "curl_impersonate":
        kwargs["http_version"] = "v1"
    return send, kwargs


funda_transport._FundaTransport._sender = _sender_http1


class _Http1Session(curl_requests.Session):
    def request(self, method, url, **kwargs):
        kwargs.setdefault("http_version", "v1")
        return super().request(method, url, **kwargs)


def _web_session_http1(self):
    if self._web_session is None:
        self._web_session = _Http1Session(impersonate="chrome124")
        self._web_session.headers.update(
            {
                "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "accept-language": "nl-NL,nl;q=0.9,en;q=0.8",
            }
        )
    return self._web_session


Funda.web_session = property(_web_session_http1)


def _clean_listing(item) -> dict:
    address = item.address
    street = f"{address.street_name} {address.house_number}"
    suffix = address.house_number_suffix
    if suffix:
        street += suffix if ("-" in suffix or "+" in suffix) else f" {suffix}"

    return {
        "address": street,
        "city": item.city or "",
        "price": int(item.price.amount or 0),
        "sqm": int(item.living_area or -1),
        "url": item.url,
    }


def search(search: dict, max_pages: int = 3) -> list[dict]:
    locations = search.get("cities") or [None]
    filters = {
        "category": "buy",
        "min_price": search.get("min_price") or None,
        "max_price": search.get("max_price") or None,
        "min_area": search.get("min_sqm") or None,
        "max_area": search.get("max_sqm") or None,
        "min_rooms": search.get("min_rooms") or None,
        "max_rooms": search.get("max_rooms") or None,
        "min_bedrooms": search.get("min_bedrooms") or None,
        "max_bedrooms": search.get("max_bedrooms") or None,
        "min_construction_year": search.get("min_year") or None,
        "max_construction_year": search.get("max_year") or None,
        "object_type": search.get("object_types") or None,
        "energy_label": search.get("energy_labels") or None,
        "sort": "newest",
    }
    if search.get("radius_km"):
        if len(locations) != 1:
            raise ValueError("Radius search requires exactly one location")
        filters["radius_km"] = search["radius_km"]

    filters = {key: value for key, value in filters.items() if value is not None}
    logger.info(
        "Funda search: locations=%s filters=%s transport=curl_impersonate-http1",
        locations,
        filters,
    )

    results = []
    with Funda(timeout=30, max_retries=3) as client:
        if len(locations) == 1:
            iterator = client.iter_search(locations[0], max_pages=max_pages, **filters)
        else:
            iterator = client.iter_search(locations, max_pages=max_pages, **filters)
        for item in iterator:
            try:
                results.append(_clean_listing(item))
            except (AttributeError, TypeError, ValueError) as exc:
                logger.warning("Could not parse Funda listing: %s", exc)
    return results
