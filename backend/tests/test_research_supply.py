import json

import httpx
import pytest

from app.research_pilot import discover


def known(value, strength="HARD"):
    return {"state": "KNOWN", "value": value, "strength": strength}


@pytest.mark.parametrize("city_consensus", [True, False])
async def test_place_fallback_uses_one_proven_city_and_keeps_proximity_unknown(
    monkeypatch, city_consensus
):
    card = {
        "id": "one",
        "title": "Publisher rental",
        "url": "https://eno.vn/listings/one",
        "status": "active",
        "price": 3_000_000,
        "price_unit": "VND/month",
        "listing_type": "rent",
        "subcategory": "room-rental",
        "description": "3,000,000 VND/month",
        "city": "Sample City",
        "district": "Sample District",
    }
    wrong = {**card, "id": "two", "url": "https://eno.vn/listings/two", "city": "Elsewhere"}
    requests = []

    def fetch(req):
        if req.url.path == "/api/":
            return httpx.Response(
                200,
                json={
                    "features": [
                        {
                            "properties": {
                                "name": f"Example Campus ({index})",
                                "city": city,
                                "countrycode": "VN",
                            },
                            "geometry": {"type": "Point", "coordinates": [106, 10]},
                        }
                        for index, city in enumerate(
                            ["Sample City", "sample city" if city_consensus else "Elsewhere"]
                        )
                    ],
                },
            )
        if req.method == "GET":
            return httpx.Response(200, text="<main></main>")
        method = json.loads(req.content)["params"]
        args = method["arguments"]
        requests.append(args)
        if method["name"] == "get_listing_details":
            result = {"listing": {"one": card, "two": wrong}[args["id"]]}
        else:
            result = {"listings": [card, wrong] if args.get("province") == "Sample City" else []}
        return httpx.Response(200, json={"result": {"structuredContent": result}})

    transport = httpx.MockTransport(fetch)
    client = httpx.AsyncClient(transport=transport)
    monkeypatch.setattr("app.research_pilot.httpx.AsyncClient", lambda **kwargs: client)
    document = {
        "items": {"location.anchor": known("Example Campus"), "commute.mode": known("WALK")}
    }
    report = await discover(4_000_000, "Example Campus", document=document)
    if city_consensus:
        assert [row.url for row in report["leads"]] == [card["url"]]
        assert report["leads"][0].match_group == "NEEDS_VERIFICATION"
        assert not report["summary"]["matched"]
        assert {g.field for g in report["leads"][0].criteria_gaps} == {
            "location.anchor",
            "commute.mode",
        }
        assert [r["id"] for r in requests if "id" in r] == ["one"]
    else:
        assert not report["leads"]
        assert not any(r.get("province") == "Sample City" for r in requests)
    assert report["area"] == "Example Campus"


@pytest.mark.parametrize(
    ("detail_change", "expected"),
    [
        ({}, "MONTHLY_MENTION"),
        ({"title": "", "description": "7,5 triệu/tháng. Hợp đồng 12 tháng."}, "MONTHLY_MENTION"),
        ({"price_month": 7_700_000}, "UNCERTAIN_DETAIL"),
        ({"description": "8,000,000 VND/month"}, "UNCERTAIN_DETAIL"),
        ({"city": "Elsewhere"}, None),
        ({"district": "Elsewhere"}, None),
        ({"type": "house"}, None),
    ],
)
async def test_monthly_feed_requires_same_listing_and_consistent_public_fields(
    detail_change, expected
):
    from app.research_helprent import read_helprent
    from app.research_reads import PublisherReads

    card = {
        "slug": "test",
        "url": "https://helprentdanang.com/danang/rentals/apartment/test/",
        "price_month": 7_500_000,
        "currency": "VND",
        "city": "Da Nang",
        "city_slug": "danang",
        "district": "Son Tra",
        "type": "apartment",
        "term": "long",
    }

    def fetch(req):
        if req.url.path.endswith("/test/"):
            return httpx.Response(
                200, json={**card, "title": "An apartment", "area_sqm": 42, **detail_change}
            )
        assert dict(req.url.params)["type"] == "apartment"
        if req.url.params.get("price_min") == "8000001":
            return httpx.Response(200, json={"total": 0, "results": []})
        assert dict(req.url.params)["price_max"] == "8000000"
        return httpx.Response(200, json={"total": 1, "results": [card]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        reads = PublisherReads(client, discovery_budget=2, detail_budget=7)
        document = {
            "items": {
                "property_type": known(["APARTMENT"]),
                "budget.target": known(8_000_000, "SOFT"),
            }
        }
        count, rows = await read_helprent(reads, None, document)
    assert count == 1
    if expected:
        assert [row.evidence for row in rows] == [expected]
        assert rows[0].floor_area_m2 == 42
    else:
        assert not rows


@pytest.mark.parametrize(
    ("quote", "rented_markup", "city", "expected"),
    [
        ("2 triệu 300 /tháng", "", "Cần Thơ", "MONTHLY_MENTION"),
        ("2 triệu 300 /tháng/người", "", "Cần Thơ", "UNCERTAIN_DETAIL"),
        ("2 triệu 900 /tháng", "", "Cần Thơ", "UNCERTAIN_DETAIL"),
        ("2 triệu 300 /tháng", '<div class="ctl-rented-note"></div>', "Cần Thơ", None),
        ("2 triệu 300 /tháng", "", "Khác", None),
    ],
)
def test_local_reference_uses_visible_monthly_rent_and_excludes_rented_listings(
    quote, rented_markup, city, expected
):
    from app.listing_evidence import Lead
    from app.research_cantho_land import COPYRIGHT, ORIGIN, SOURCE, listing_detail

    card = Lead(
        url=f"{ORIGIN}/san-pham/sample-12/",
        title="Sample",
        rent_vnd=2_300_000,
        price_quote="2.300.000đ",
        source=SOURCE,
        attribution=COPYRIGHT,
    )
    record = {
        "@type": "RealEstateListing",
        "url": card.url,
        "address": {
            "streetAddress": f"Đường A, {city}",
            "addressCountry": city,
            "addressRegion": "Quận Một",
        },
        "offers": {"priceCurrency": "USD", "availability": "https://schema.org/InStock"},
    }
    html = f"""
    <div class="page-title-wrap"><span class="item-price">2.300.000đ</span></div>
    <div class="description-content">{rented_markup}
    <p>Giá thuê: {quote}<br/>Cọc: 4 triệu<br/>Tiền điện: 3,5k/kWh</p></div>
    <script type="application/ld+json">{json.dumps(record)}</script>
    """
    row = listing_detail(html, card)
    assert (row.evidence if row else None) == expected
    if row:
        assert row.attribution == COPYRIGHT
        assert row.detail_price_quote == (quote if expected == "MONTHLY_MENTION" else None)


def test_directory_picks_requested_landmark_with_word_boundaries_and_exact_host():
    from app.research_cantho_land import ORIGIN, catalog_from_index

    index = f"""
- [Nhà gần University East City]({ORIGIN}/east-campus/)
- [Nhà gần University City]({ORIGIN}/campus/)
- [Nhà gần University City](https://example.org/campus/)
"""
    assert catalog_from_index(index, "University City", ["ROOM"]) == f"{ORIGIN}/campus/"
    assert catalog_from_index(index, "Unknown Place", ["ROOM"]) is None
