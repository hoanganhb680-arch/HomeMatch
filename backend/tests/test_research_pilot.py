import json

import httpx
import pytest

from app.listing_evidence import Lead, detail_evidence, published_floor_area
from app.research_eno import read_eno
from app.research_pilot import (
    across_districts,
    campus_leads,
    read_campus,
)


@pytest.mark.parametrize(
    ("area", "path", "query"),
    [
        ("", "/ha-noi", {}),
        ("Tây Hồ", "/ha-noi/tay-ho", {}),
        ("Phường Tây Hồ", "/ha-noi/phuong-tay-ho", {}),
        ("Ngõ Mới", "/tim-phong", {"q": "Ngõ Mới", "province": "ha-noi"}),
        ("PTIT Hà Đông", "/gan-ptit-ha-dong", {}),
    ],
)
async def test_geographic_scope_is_forwarded_to_each_source(area, path, query):
    gets = []
    queries = []

    def fetch(req):
        if req.method == "POST":
            queries.append(json.loads(req.content)["params"]["arguments"])
            return httpx.Response(200, json={"result": {"structuredContent": {"listings": []}}})
        if req.url.path == "/khu-vuc":
            return httpx.Response(
                200,
                text='<main><a href="/ha-noi/tay-ho">Tây Hồ</a><a href="/ha-noi/phuong-tay-ho">Phường Tây Hồ</a><a href="/gan-ptit-ha-dong">PTIT</a></main>',
            )
        gets.append((req.url.path, dict(req.url.params)))
        return httpx.Response(200, text='<main><div class="empty-state"></div></main>')

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        assert await read_campus(client, 4000000, area) == (0, [])
        assert await read_eno(client, 4000000, area) == (0, [])
    assert gets == [(path, query)]
    assert queries[0]["province"] == "Ha Noi"
    assert queries[0].get("q") == (area or None)


def test_city_shortlist_balances_districts_while_preserving_order_within_each():
    def lead(district, slug):
        return Lead(
            title=slug,
            url=f"https://trohanoi.com/ha-noi/{district}/{slug}",
            price_quote="3 triệu/tháng",
            rent_vnd=3000000,
            source="Trọ Hà Nội",
        )

    rows = [lead("west", "a"), lead("west", "b"), lead("east", "c"), lead("north", "d")]
    assert [r.title for r in across_districts(rows)] == ["a", "c", "d", "b"]


async def test_city_expansion_reads_uncovered_published_areas_with_one_shared_detail_budget(
    monkeypatch,
):
    monkeypatch.setattr("app.research_pilot.DETAIL_BUDGET", 2)

    def card(area, name):
        return f'<article class="listing"><h3><a href="/ha-noi/{area}/{name}">{name}</a></h3><span class="ink-price-value">2 triệu/tháng</span></article>'

    details = []

    def fetch(req):
        path = req.url.path
        if path == "/ha-noi":
            return httpx.Response(
                200,
                text=card("a", "room1")
                + (
                    '<a rel="next" href="/ha-noi?page=2"></a>'
                    if not req.url.query
                    else card("a", "room2")
                ),
            )
        if path == "/khu-vuc":
            return httpx.Response(
                200,
                text="<main><table><tbody><tr><td>Ward</td><td></td><td>A, B, C, D</td></tr></tbody></table>"
                '<div class="directory"><a href="/ha-noi/a">A</a><a href="/ha-noi/b">B</a><a href="/ha-noi/c">C</a></div></main>',
            )
        if path == "/ha-noi/b":
            return httpx.Response(200, text=card("b", "room3"))
        if path == "/ha-noi/c":
            return httpx.Response(503)
        assert path in ("/ha-noi/a/room1", "/ha-noi/b/room3")
        details.append(path)
        return httpx.Response(200, text='<p class="detail-copy">2 triệu/tháng</p>')

    pages = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        count, results = await read_campus(client, None, "", pages)
    assert count == 4 and len(results) == 3 and len(set(details)) == 2
    assert pages == [
        "https://trohanoi.com/ha-noi",
        "https://trohanoi.com/ha-noi?page=2",
        "https://trohanoi.com/ha-noi/b",
    ]


async def test_eno_reads_each_listing_id_once_and_keeps_stale_or_mismatched_evidence_out():
    base = {
        "price": 3320000,
        "title": "Studio",
        "subcategory": "room-rental",
        "listing_type": "rent",
        "price_unit": "VND/month",
    }
    rows = [dict(base, id=k, url=f"https://eno.vn/listings/{k}") for k in ("a", "b", "c", "d")]
    reads = []

    def fetch(req):
        call = json.loads(req.content)["params"]
        if call["name"] == "search_listings":
            result = {"listings": [*rows, rows[0]]}
        else:
            key = call["arguments"]["id"]
            reads.append(key)
            entry = next(r for r in rows if r["id"] == key)
            detail = dict(
                entry,
                status="active",
                description="3,32 triệu/tháng",
                posted_at="2026-01-02T18:00:00Z",
            )
            detail.update(
                {
                    "b": {"status": "archived"},
                    "c": {"price": 8000000},
                    "d": {"id": "different"},
                }.get(key, {})
            )
            result = {"listing": detail}
        return httpx.Response(200, json={"result": {"structuredContent": result}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        count, found = await read_eno(client, 4000000)
    assert count == 5 and sorted(reads) == ["a", "b", "c", "d"]
    assert [(r.url.rsplit("/", 1)[-1], r.evidence) for r in found] == [
        ("a", "MONTHLY_MENTION"),
        ("c", "UNCERTAIN_DETAIL"),
        ("d", "CARD_ONLY"),
    ]
    assert str(found[0].posted_on) == "2026-01-03"


async def test_detail_budget_reads_newest_cards_across_batches(monkeypatch):
    monkeypatch.setattr("app.research_pilot.DETAIL_BUDGET", 7)

    def fetch(request):
        if request.url.path.startswith("/ha-noi/"):
            return httpx.Response(200, text='<p class="detail-copy">2,9 triệu/tháng</p>')
        return httpx.Response(
            200,
            text="".join(
                f'<article class="listing"><h3><a href="/ha-noi/{i}">Studio</a></h3><time datetime="2026-01-{i:02}"></time>'
                '<span class="ink-price-value">2,9 triệu/tháng</span></article>'
                for i in range(1, 10)
            ),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        _, rows = await read_campus(client, 3000000)
    assert [r.posted_on.day for r in rows if r.evidence == "MONTHLY_MENTION"] == [
        9,
        8,
        7,
        6,
        5,
        4,
        3,
    ]
    assert [r.posted_on.day for r in rows if r.evidence == "CARD_ONLY"] == [2, 1]


@pytest.mark.parametrize(("status", "expected"), [(404, []), (410, []), (503, ["CARD_ONLY"])])
async def test_removed_page_is_not_a_candidate_but_transient_failure_stays_uncertain(
    status, expected
):
    listing = '<article class="listing"><h3><a href="/ha-noi/a">A</a></h3><span class="ink-price-value">3 triệu/tháng</span></article>'

    def fetch(request):
        return (
            httpx.Response(status)
            if request.url.path == "/ha-noi/a"
            else httpx.Response(200, text=listing)
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        _, rows = await read_campus(client, 3_000_000)
    assert [r.evidence for r in rows] == expected


@pytest.mark.parametrize(
    ("availability", "price", "expected"),
    [
        ("InStock", 3000000, "MONTHLY_MENTION"),
        ("InStock", 4500000, "UNCERTAIN_DETAIL"),
        ("SoldOut", 3000000, None),
    ],
)
async def test_detail_uses_only_the_subject_listing_and_preserves_price_excerpt(
    availability, price, expected
):
    listing = '<article class="listing"><h3><a href="/ha-noi/a">A</a></h3><span class="ink-price-value">3 triệu/tháng</span></article>'

    def fetch(request):
        if request.url.path != "/ha-noi/a":
            return httpx.Response(200, text=listing)
        subject = {
            "@type": "RealEstateListing",
            "url": str(request.url),
            "datePosted": "2026-01-02T19:00:00+07:00",
            "about": {"address": {"streetAddress": "Ngõ thử nghiệm"}},
            "offers": {
                "availability": "https://schema.org/" + availability,
                "price": price,
                "priceCurrency": "VND",
                "priceSpecification": {"unitCode": "MON", "price": price, "priceCurrency": "VND"},
            },
        }
        other = dict(
            subject,
            url="https://trohanoi.com/ha-noi/b",
            datePosted="2020-01-01",
            offers={"availability": "https://schema.org/SoldOut"},
        )
        data = json.dumps({"@graph": [other, subject]})
        return httpx.Response(
            200,
            text=f'<script type="application/ld+json">{data}</script><p class="detail-copy">Thuê 3 TRIỆU/tháng.</p>',
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        _, rows = await read_campus(client, 3_000_000)
    if expected is None:
        assert rows == []
    else:
        (row,) = rows
        assert (row.evidence, row.street_address, str(row.posted_on)) == (
            expected,
            "Ngõ thử nghiệm",
            "2026-01-02",
        )
        if expected == "MONTHLY_MENTION":
            assert row.detail_price_quote == "3 TRIỆU/tháng"


async def test_eno_keeps_valid_siblings_when_one_record_has_invalid_metadata():
    valid = {
        "price": 3_450_000,
        "url": "https://eno.vn/listings/valid",
        "title": "Studio",
        "subcategory": "room-rental",
        "listing_type": "rent",
        "price_unit": "VND/month",
    }
    rows = [None, dict(valid, title=None), dict(valid, url="https://[invalid"), valid]
    response = {"result": {"structuredContent": {"listings": rows}}}
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=response))
    ) as client:
        count, leads = await read_eno(client, 3_500_000)
    assert count == len(rows)
    assert [lead.url for lead in leads] == [valid["url"]]


async def test_linked_detail_supplies_monthly_observation_and_attributed_origin():
    def fetch(request):
        page = (
            '<article class="listing"><h3><a href="/ha-noi/a">Studio A</a></h3>'
            '<span class="ink-price-value">2,85 triệu/tháng</span></article>'
        )
        detail = (
            '<div class="detail-source"><strong>facebook</strong></div>'
            '<p class="detail-copy">2.850.000 đồng/tháng</p>'
        )
        return httpx.Response(200, text=detail if request.url.path == "/ha-noi/a" else page)

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        count, leads = await read_campus(client, 3_000_000)
    assert count == 1
    assert leads[0].publisher_origin == "Facebook"
    assert leads[0].evidence == "MONTHLY_MENTION"


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Tiền thuê 2,85 triệu/tháng. Hỗ trợ 500 nghìn.", "MONTHLY_MENTION"),
        ("Giá từ 2.850.000 đồng/tháng", "UNCERTAIN_DETAIL"),
        ("Tiền thuê 5,7 triệu/tháng. Cọc 2,85 triệu.", "UNCERTAIN_DETAIL"),
        ("Thu theo tuần 2,85 triệu", "UNCERTAIN_DETAIL"),
        ("2,85 triệu/tháng/người", "UNCERTAIN_DETAIL"),
        ("Giá phòng 8.250.000; khoản hỗ trợ 2,85 triệu/tháng", "UNCERTAIN_DETAIL"),
        ("Giá từ 2,4 đến 2,85 triệu/tháng", "UNCERTAIN_DETAIL"),
        ("2,85 triệu/tháng. 4.100 đ/kWh", "MONTHLY_MENTION"),
        ("2,85 triệu/tháng. 3.750 đồng/số", "MONTHLY_MENTION"),
        ("2,85 triệu/tháng. 29.000 đồng/m³", "MONTHLY_MENTION"),
        ("2,85 triệu/tháng. 4,2 triệu/tháng. 4.100 đ/kWh", "UNCERTAIN_DETAIL"),
        ("2,85 triệu/người. 4.100 đ/kWh", "UNCERTAIN_DETAIL"),
        ("2,85 triệu/tháng/kWh", "UNCERTAIN_DETAIL"),
    ],
)
def test_monthly_amount_in_listing_details(description, expected):
    assert detail_evidence(description, 2_850_000) == expected


@pytest.mark.parametrize("symbol", ["≤", "<", "<=", "≈"])
def test_monthly_bound_or_approximation_is_not_an_exact_price(symbol):
    assert detail_evidence(f"{symbol} 3,27 triệu/tháng", 3_270_000) == "UNCERTAIN_DETAIL"


@pytest.mark.parametrize(
    "offer,conflict",
    [
        ({"lowPrice": "3200000", "highPrice": "8000000"}, True),
        ({"priceSpecification": {"minPrice": 3200000, "maxPrice": 3200000}}, False),
        ({"priceSpecification": {"referenceQuantity": {"value": 2, "unitCode": "MON"}}}, True),
        ({"priceSpecification": {"referenceQuantity": {"value": 1, "unitCode": "DAY"}}}, True),
    ],
)
def test_offer_bounds_and_billing_quantity_are_checked(offer, conflict):
    from app.research_pilot import contradicts_rent

    assert contradicts_rent(offer, 3_200_000) is conflict


def test_list_price_must_agree_with_title_and_filters_apply_before_ranking():
    def card(slug, title, quote):
        return f'<article class="listing"><h3><a href="/ha-noi/{slug}">{title}</a></h3><span class="ink-price-value">{quote}</span></article>'

    cards = [
        card("a", "8 triệu", "3,2 triệu/tháng"),
        card("b", "Phòng A", "8,1 triệu/tháng"),
        card("c", "Phòng B", "2,91 triệu/tháng"),
        card("d", "Phòng C", "3 triệu/ngày"),
        card("e", "Giá từ 2,5 triệu", "2,5 triệu/tháng"),
    ]
    count, rows = campus_leads("".join(cards), 3_200_000)
    assert count == 5
    assert [(row.url, row.rent_vnd) for row in rows] == [
        ("https://trohanoi.com/ha-noi/c", 2_910_000)
    ]


async def test_read_campus_checks_more_cards_after_uncertain_first_page():
    def fetch(request):
        if request.url.path.startswith("/ha-noi/"):
            n = int(request.url.path.split("/")[-1])
            prefix = "từ " if n <= 5 else ""
            return httpx.Response(200, text=f'<p class="detail-copy">{prefix}{n} triệu/tháng</p>')
        return httpx.Response(
            200,
            text="".join(
                f'<article class="listing"><h3><a href="/ha-noi/{n}">Phòng {n}</a></h3>'
                f'<span class="ink-price-value">{n} triệu/tháng</span></article>'
                for n in range(1, 7)
            ),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        count, leads = await read_campus(client, 6_500_000)
    assert count == 6
    assert [r.rent_vnd for r in leads if r.evidence == "MONTHLY_MENTION"] == [6_000_000]


def test_hard_surface_prefers_supported_rooms_and_drops_published_violations():
    from datetime import date

    from app.research_pilot import shortlists

    def row(label, area, price_evidence="MONTHLY_MENTION"):
        return Lead(
            title=label,
            url=label,
            price_quote="fixture",
            rent_vnd=1730000,
            source="test",
            evidence=price_evidence,
            floor_area_m2=area,
            posted_on=date(2025, 3, 17) if area is None else None,
        )

    rows = [
        row("unknown", None),
        row("small", 23.25),
        row("enough", 24.5),
        row("no price", 40, "CARD_ONLY"),
    ]
    heads, uncertain = shortlists(rows, citywide=False, min_m2=24.5)
    assert [v.title for v in heads] == ["enough", "unknown"]
    assert [v.title for v in uncertain] == ["no price"]
    heads, _ = shortlists(rows, citywide=False, min_m2=None)
    assert {v.title for v in heads} == {"unknown", "small", "enough"}


@pytest.mark.parametrize(
    ("size", "title", "expected"),
    [
        ({"value": 28.5, "unitCode": "MTK"}, "Studio 28,5 m²", 28.5),
        ({"value": 28.5, "unitCode": "MTK"}, "Studio overlooking shared lobby", None),
        ({"value": 28.5, "unitCode": "MTK"}, "Studio 12 m²", None),
        ({"value": 28.5, "unitCode": "MTK"}, "Studio 18–28,5 m²", None),
        ({"value": 28.5, "unitCode": "FTK"}, "Studio 28,5 m²", None),
        ({"value": 28.5, "unitCode": "MTK", "minValue": 20}, "Studio 28,5 m²", None),
    ],
)
def test_subject_floor_size_needs_independent_advertised_unit_measure(size, title, expected):
    assert (
        published_floor_area({"about": {"@type": "Apartment", "floorSize": size}}, title)
        == expected
    )


def test_top_five_exposes_requested_gaps_and_keeps_unverified_price_separate():
    from app.research_pilot import assess_leads, shortlists

    def known(value, strength="HARD"):
        return {"state": "KNOWN", "strength": strength, "value": value}

    profile = {
        "items": {
            "floor_area.min": known(23),
            "budget.max": known(4900000),
            "budget.cost_scope": known("TOTAL_COST"),
            "living_rules.pets": known(["CAT"]),
            "amenities.parking": known(True, "SOFT"),
            "location.area": known("Long Biên"),
            "amenities.balcony": {"state": "INDIFFERENT"},
            "priorities": known({"order": ["budget"]}),
        },
        "unresolved_notes": [
            {"text": "Ban công hoặc sân chung", "state": "UNRESOLVED"},
            {"text": "cũ", "state": "RESOLVED"},
        ],
    }
    base = Lead(
        title="Tin đăng",
        url="https://trohanoi.com/ha-noi/long-bien/base",
        street_address="Đường A, Long Biên, Hà Nội",
        source="Trọ Hà Nội",
        rent_vnd=4400000,
        price_quote="4,4 triệu",
        evidence="MONTHLY_MENTION",
        floor_area_m2=24,
    )
    missing = base.model_copy(update={"floor_area_m2": None, "url": base.url + "/b"})
    small = base.model_copy(update={"floor_area_m2": 22})
    card = base.model_copy(update={"evidence": "CARD_ONLY", "floor_area_m2": None})
    candidates = assess_leads([missing, small, card, base], profile, "Long Biên")
    leads, uncertain = shortlists(candidates, citywide=False, min_m2=23)
    assert [r.floor_area_m2 for r in leads] == [24, None]
    assert [r.evidence for r in uncertain] == ["CARD_ONLY"]

    def gaps(row):
        return {g.field: (g.value, g.strength, g.status) for g in row.criteria_gaps}

    expected = {"budget.max", "budget.cost_scope", "living_rules.pets", "amenities.parking"}
    assert gaps(leads[0]).keys() == expected
    assert gaps(leads[1]).keys() == expected | {"floor_area.min"}
    assert gaps(leads[1])["living_rules.pets"] == (["CAT"], "HARD", "UNKNOWN")
    assert gaps(leads[1])["amenities.parking"] == (True, "SOFT", "UNKNOWN")
    assert gaps(uncertain[0]).keys() == expected | {"floor_area.min"}
    assert next(g for g in leads[0].criteria_gaps if g.field == "budget.max").reason == "TOTAL_COST"
    unknown_address = base.model_copy(update={"street_address": None})
    assert "location.area" in gaps(assess_leads([unknown_address], profile, "Long Biên")[0])


async def test_search_uses_snapshot_for_ranking_missing_fields_and_open_conditions(monkeypatch):
    from app.research_pilot import discover

    row = Lead(
        title="Candidate",
        url="https://example.org/base",
        source="fixture",
        rent_vnd=3050000,
        price_quote="monthly",
        evidence="MONTHLY_MENTION",
    )

    async def catalog(client, ceiling, area, pages):
        return 3, [
            row.model_copy(update={"url": row.url + "/a"}),
            row.model_copy(update={"url": row.url + "/b", "street_address": "Phố A, Tây Hồ"}),
            row.model_copy(update={"url": row.url + "/c", "evidence": "CARD_ONLY"}),
        ]

    async def empty(client, ceiling, area):
        return 0, []

    monkeypatch.setattr("app.research_pilot.read_campus", catalog)
    monkeypatch.setattr("app.research_pilot.read_eno", empty)
    condition = {"text": "Gác riêng hoặc sân", "state": "UNRESOLVED"}
    document = {
        "items": {
            "location.area": {"state": "KNOWN", "value": "Tây Hồ", "strength": "HARD"},
            "budget.max": {"state": "KNOWN", "value": 3500000, "strength": "HARD"},
            "budget.cost_scope": {"state": "KNOWN", "value": "RENT_ONLY"},
        },
        "unresolved_notes": [condition, condition, {"text": "cũ", "state": "RESOLVED"}],
    }
    report = await discover(3500000, "Tây Hồ", document=document)
    first, second = report["leads"]
    assert first.url.endswith("/b") and not first.criteria_gaps
    assert [gap.field for gap in second.criteria_gaps] == ["location.area"]
    assert {gap.field for gap in report["uncertain"][0].criteria_gaps} == {
        "budget.max",
        "budget.cost_scope",
        "location.area",
    }
    assert report["unverified_conditions"] == [condition["text"]]
