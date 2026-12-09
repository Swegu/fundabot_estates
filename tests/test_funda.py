import json
from urllib.parse import parse_qs, urlparse

import pytest

pytest.importorskip("bs4")
pytest.importorskip("curl_cffi")

from app import funda  # noqa: E402


def test_build_funda_link_basic_and_year_overlap():
    url = funda.build_funda_link({
        "cities": ["Den Haag"],
        "radius_km": 10,
        "min_price": 300000,
        "max_price": 500000,
        "min_sqm": 80,
        "max_sqm": 150,
        "min_year": 1990,
        "max_year": 2026,
        "object_types": ["house", "apartment"],
        "energy_labels": ["A", "B"],
        "publication_days": 3,
    })
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    assert parsed.path == "/zoeken/koop"
    assert params["selected_area"] == ["den-haag"]
    assert params["radius_search"] == ["10"]
    assert params["price"] == ["300000-500000"]
    assert params["floor_area"] == ["80-150"]
    assert json.loads(params["object_type"][0]) == ["house", "apartment"]
    assert json.loads(params["energy_label"][0]) == ["A", "B"]
    assert json.loads(params["construction_period"][0]) == [
        "1981_to_1990",
        "1991_to_2000",
        "2001_to_2010",
        "2011_to_2020",
        "after_2020",
    ]
    assert params["publication_date"] == ["3"]


def test_build_funda_link_radius_requires_single_city():
    with pytest.raises(ValueError, match="exactly one location"):
        funda.build_funda_link({"cities": ["rotterdam", "utrecht"], "radius_km": 10})


def test_parse_sqm_and_clean_detail():
    assert funda._parse_sqm("112 m²") == 112
    assert funda._parse_sqm("1.250 m2") == 1250
    assert funda._parse_sqm(None) == -1

    detail_html = """
    <html><head>
      <script type="application/ld+json">
      {
        "@type": ["Product", "Residence"],
        "url": "https://www.funda.nl/detail/koop/rotterdam/huis-1/",
        "address": {"streetAddress": "Coolsingel 10", "addressLocality": "Rotterdam"},
        "offers": {"price": 425000}
      }
      </script>
    </head><body>
      <dl>
        <dt>Woonoppervlakte</dt><dd>105 m²</dd>
        <dt>Aantal kamers</dt><dd>4 kamers (3 slaapkamers)</dd>
        <dt>Energielabel</dt><dd>A+</dd>
        <dt>Bouwjaar</dt><dd>2015</dd>
      </dl>
    </body></html>
    """
    parsed = funda._clean_detail(detail_html, "https://www.funda.nl/detail/koop/rotterdam/huis-1/")
    assert parsed == {
        "address": "Coolsingel 10",
        "city": "Rotterdam",
        "price": 425000,
        "sqm": 105,
        "rooms": 4,
        "bedrooms": 3,
        "energy_label": "A+",
        "year": 2015,
        "url": "https://www.funda.nl/detail/koop/rotterdam/huis-1/",
    }


def test_search_one_location_skips_seen_urls(monkeypatch):
    search_html = """
    <html><head>
      <script data-hid="result-list-metadata" type="application/ld+json">
      {
        "url": "https://www.funda.nl/zoeken/koop?selected_area=rotterdam",
        "itemListElement": [
          {"url": "https://www.funda.nl/detail/koop/rotterdam/huis-old/"},
          {"url": "https://www.funda.nl/detail/koop/rotterdam/huis-new/"}
        ]
      }
      </script>
    </head></html>
    """
    detail_html = """
    <html><head>
      <script type="application/ld+json">
      {
        "@type": "Product",
        "url": "https://www.funda.nl/detail/koop/rotterdam/huis-new/",
        "address": {"streetAddress": "Nieuweweg 5", "addressLocality": "Rotterdam"},
        "offers": {"price": 390000}
      }
      </script>
    </head><body><dl><dt>Woonoppervlakte</dt><dd>92 m²</dd></dl></body></html>
    """
    fetched_urls = []

    def fake_fetch(_session, url, timeout=30):
        fetched_urls.append(url)
        return search_html if "/zoeken/koop" in url else detail_html

    monkeypatch.setattr(funda, "_fetch_with_session", fake_fetch)

    results = funda._search_one_location(
        session=None,
        search={"cities": ["rotterdam"]},
        location="rotterdam",
        max_pages=1,
        skip_urls={"https://www.funda.nl/detail/koop/rotterdam/huis-old/"},
    )
    assert len(results) == 1
    assert results[0]["address"] == "Nieuweweg 5"
    assert fetched_urls == [
        "https://www.funda.nl/zoeken/koop?selected_area=rotterdam",
        "https://www.funda.nl/detail/koop/rotterdam/huis-new/",
    ]
