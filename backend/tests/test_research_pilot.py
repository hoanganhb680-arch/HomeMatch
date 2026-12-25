import json
from datetime import UTC, datetime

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
        ("Quận Tây Hồ", "/ha-noi/tay-ho", {}),
        ("Phường Tây Hồ", "/ha-noi/phuong-tay-ho", {}),
        ("Ngõ Mới", "/tim-phong", {"q": "Ngõ Mới"}),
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
    assert queries[0].get("province") == (area or None)
    assert [call["q"] for call in queries if "q" in call] == ([area] if area else [])
    assert all(call["category"] == "rentals" for call in queries)


@pytest.mark.parametrize("area", ["Đà Nẵng", "Hải Phòng", "Khu vực chưa có trong danh mục"])
def test_nationwide_evidence_uses_published_place_names(area):
    from app.publisher_locality import compare_locality

    assert compare_locality(area, None, area, None) == ("PASS", area)
    assert compare_locality("Quận Mới", None, area, None, typed_district="Mới") == ("PASS", "Mới")
    assert compare_locality("Quận Khác", None, area, None, typed_district="Mới")[0] == "DIFFERS"
    assert compare_locality("Tên trường", None, area, "Đường Tên trường")[0] == "UNKNOWN"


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


@pytest.mark.parametrize("detail_limit", [0, 2])
async def test_eno_groups_url_aliases_by_native_listing_id_before_budget(detail_limit):
    common = {
        "title": "Studio",
        "price": 3320000,
        "subcategory": "room-rental",
        "listing_type": "rent",
        "price_unit": "VND/month",
    }
    cards = [
        dict(common, id=listing_id, url=f"https://eno.vn/listings/{slug}")
        for listing_id, slug in (("one", "a"), ("one", "b"), ("two", "c"), (None, "d"))
    ]
    reads = []

    def fetch(req):
        call = json.loads(req.content)["params"]
        if call["name"] == "search_listings":
            result = {"listings": cards}
        else:
            listing_id = call["arguments"]["id"]
            reads.append(listing_id)
            card = cards[1 if listing_id == "one" else 2]
            result = {"listing": dict(card, status="active", description="3,32 triệu/tháng")}
        return httpx.Response(200, json={"result": {"structuredContent": result}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        count, rows = await read_eno(client, None, detail_limit=detail_limit)
    assert count == 4
    assert sorted(reads) == (["one", "two"] if detail_limit else [])
    assert len(rows) == 3
    assert {r.url for r in rows} == {
        card["url"] for card in (cards[bool(detail_limit)], *cards[2:])
    }
    assert sum(r.evidence == "MONTHLY_MENTION" for r in rows) == detail_limit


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
        ("Tiền thuê 2,85 triệu/tháng. Hỗ trợ 500 nghìn.", "UNCERTAIN_DETAIL"),
        ("Giá từ 2.850.000 đồng/tháng", "UNCERTAIN_DETAIL"),
        ("Tiền thuê 5,7 triệu/tháng. Cọc 2,85 triệu.", "UNCERTAIN_DETAIL"),
        ("Thu theo tuần 2,85 triệu", "UNCERTAIN_DETAIL"),
        ("2,85 triệu/tháng/người", "UNCERTAIN_DETAIL"),
        ("Giá phòng 8.250.000; khoản hỗ trợ 2,85 triệu/tháng", "UNCERTAIN_DETAIL"),
        ("Giá từ 2,4 đến 2,85 triệu/tháng", "UNCERTAIN_DETAIL"),
        ("2,85 triệu/tháng. 4.100 đ/kWh", "MONTHLY_MENTION"),
        ("2,85 triệu/tháng. Hợp đồng 12 tháng.", "MONTHLY_MENTION"),
        ("Rent: 2.85 million VND per month.", "MONTHLY_MENTION"),
        ("Rent: 2,850,000 đ a month.", "MONTHLY_MENTION"),
        ("Rent: 2.85 million VND per person per month.", "UNCERTAIN_DETAIL"),
        ("Rent: 2,850,000 đ a month. 25,779 đ per US dollar.", "UNCERTAIN_DETAIL"),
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
        published_locality="Long Biên",
        published_region="Hà Nội",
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
    unknown_address = base.model_copy(update={"street_address": None, "published_locality": None})
    assert "location.area" in gaps(assess_leads([unknown_address], profile, "Long Biên")[0])


@pytest.mark.parametrize("policy", ["standard", "corroborated", "linked"])
async def test_search_uses_snapshot_for_ranking_missing_fields_and_open_conditions(
    monkeypatch, policy
):
    monkeypatch.setenv("F02_READER_POLICY", policy)
    from app.research_pilot import discover

    row = Lead(
        title="Candidate",
        observed_at=datetime.now(UTC),
        url="https://example.org/base",
        source="fixture",
        rent_vnd=3050000,
        price_quote="monthly",
        evidence="MONTHLY_MENTION",
    )

    from app.research_scheduler import Search

    def seed(search):
        candidates = [
            row.model_copy(update={"url": row.url + "/a"}),
            row.model_copy(
                update={
                    "url": row.url + "/b",
                    "street_address": "Phố A",
                    "published_locality": "Tây Hồ",
                    "published_region": "Hà Nội",
                }
            ),
            row.model_copy(update={"url": row.url + "/c", "evidence": "CARD_ONLY"}),
        ]

        search.rows = {r.url: r for r in candidates}

    monkeypatch.setattr(Search, "seed", seed)
    condition = {"text": "Gác riêng hoặc sân", "state": "UNRESOLVED"}
    document = {
        "items": {
            "location.area": {"state": "KNOWN", "value": "Tây Hồ", "strength": "HARD"},
            "budget.max": {"state": "KNOWN", "value": 3500000, "strength": "HARD"},
            "budget.cost_scope": {"state": "KNOWN", "value": "RENT_ONLY"},
        },
        "unresolved_notes": [condition, condition, {"text": "cũ", "state": "RESOLVED"}],
    }
    # Two plausible parent regions. Even the addressed unit cannot be a confirmed match.
    unresolved = await discover(3500000, "Tây Hồ", document=document)
    if policy == "standard":
        assert len(unresolved["leads"]) == 2
        held = unresolved["leads"]
    else:
        # The reader now holds ambiguous regions outside the shortlist.
        assert not unresolved["leads"]
        held = unresolved["uncertain"]
        assert {r.url for r in held} == {row.url + suffix for suffix in ("/a", "/b", "/c")}
        assert all(r.review_reason == "AMBIGUOUS_REGION" for r in held)
    assert all(any(g.field == "location.area" for g in r.criteria_gaps) for r in held)
    document["items"]["location.area"]["value"] = "Tây Hồ, Hà Nội"
    report = await discover(3500000, "Tây Hồ, Hà Nội", document=document)
    first, second = report["leads"]
    assert first.url.endswith("/b") and not first.criteria_gaps
    assert [gap.field for gap in second.criteria_gaps] == ["location.area"]
    assert {gap.field for gap in report["uncertain"][0].criteria_gaps} == {
        "budget.max",
        "budget.cost_scope",
        "location.area",
    }
    assert report["unverified_conditions"] == [condition["text"]]
    assert report["condition_details"] == [
        {k: condition.get(k) for k in ("text", "strength", "scope")}
    ]


@pytest.mark.parametrize("evidence", ["CARD_ONLY", "MONTHLY_MENTION"])
def test_publisher_address_level_controls_both_shortlists(evidence):
    from app.research_pilot import assess_leads, shortlists

    def candidate(name, locality, region="Hà Nội", street="Đường Cầu Giấy"):
        return Lead(
            title=name,
            url=f"https://trohanoi.com/ha-noi/test/{name}",
            source="Trọ Hà Nội",
            price_quote="",
            rent_vnd=3_000_000,
            evidence=evidence,
            street_address=street,
            published_locality=locality,
            published_region=region,
        )

    rows = [
        candidate("outside", "Phường Cầu Giấy, Nam Từ Liêm"),
        candidate("inside", "Phường Yên Hòa, Cầu Giấy"),
        candidate("street", None, street="Cầu Giấy"),
        candidate("wrong-region", "Phường Yên Hòa, Cầu Giấy", region=None),
        candidate("broad", "Cầu Giấy", street="Cầu Giấy, Hà Nội"),
        candidate("ambiguous", "Cầu Giấy, Nam Từ Liêm"),
    ]
    requested = {
        "items": {"location.area": {"state": "KNOWN", "value": "Quận Cầu Giấy", "strength": "HARD"}}
    }
    rows = assess_leads(rows, requested, "Quận Cầu Giấy")
    assert [r.criteria_gaps[0].status if r.criteria_gaps else "PASS" for r in rows] == [
        "DIFFERS",
        "PASS",
        "UNKNOWN",
        "UNKNOWN",
        "UNKNOWN",
        "UNKNOWN",
    ]
    heads, uncertain = shortlists(rows, citywide=False, min_m2=None)
    results = heads + uncertain
    assert len(results) == 5 and results[0].title == "inside"
    assert "outside" not in {r.title for r in results}


def test_conditional_rent_with_unbound_second_amount_is_uncertain():
    assert (
        detail_evidence("3,5 triệu/tháng cho một người, hai người thêm 800 nghìn.", 3_500_000)
        == "UNCERTAIN_DETAIL"
    )


def test_form_overrides_keep_other_criteria_and_saved_snapshot():
    from copy import deepcopy

    from app.research_pilot import assess_leads, form_search_document

    def known(value):
        return {"state": "KNOWN", "strength": "HARD", "value": value}

    profile = {
        "items": {
            "location.area": known("Cầu Giấy"),
            "location.anchor": known("Trường A"),
            "budget.max": known(3_000_000),
            "budget.cost_scope": known("TOTAL_COST"),
            "budget.target": known(2_700_000),
            "living_rules.pets": known(["CAT"]),
        }
    }
    original = deepcopy(profile)
    query = form_search_document(profile, area="Tây Hồ", max_rent_vnd=5_000_000)
    lead = Lead(
        title="T",
        url="https://example.com",
        price_quote="",
        source="fixture",
        rent_vnd=4_500_000,
        evidence="MONTHLY_MENTION",
        street_address="Số 10",
        published_locality="Tây Hồ",
        published_region="Hà Nội",
    )
    gaps = {gap.field: gap for gap in assess_leads([lead], query, "Tây Hồ")[0].criteria_gaps}
    assert set(gaps) == {
        "budget.total_max",
        "budget.target",
        "budget.cost_scope",
        "living_rules.pets",
        "location.anchor",
    }
    assert gaps["budget.target"].reason == "TOTAL_COST"
    assert gaps["budget.total_max"].status == "DIFFERS"
    assert form_search_document(profile) == original == profile
    cleared = form_search_document(profile, area="", max_rent_vnd=None)["items"]
    assert "location.area" not in cleared and "budget.max" not in cleared


@pytest.mark.parametrize(
    ("priorities", "first"),
    [
        ({"order": ["floor_area", "budget"]}, "larger"),
        ({"order": ["budget.target", "floor_area"]}, "cheaper"),
        ({"weights": {"budget": 1, "floor_area.target": 5}}, "larger"),
        ({"weights": {"budget": 9, "floor_area": 1}}, "cheaper"),
    ],
)
def test_soft_tradeoffs_change_ranking_without_filtering(priorities, first):
    from app.research_pilot import assess_leads, shortlists

    def known(value):
        return {"state": "KNOWN", "value": value, "strength": "SOFT"}

    profile = {
        "items": {
            "budget.target": known(4_000_000),
            "floor_area.target": known(25),
            "budget.cost_scope": known("RENT_ONLY"),
            "priorities": known(priorities),
        }
    }
    result = []
    for label, size, rent in [("larger", 25, 5_000_000), ("cheaper", 20, 4_000_000)]:
        result.append(
            Lead(
                title=label,
                url="https://example.com/" + label,
                source="fixture",
                price_quote="",
                rent_vnd=rent,
                evidence="MONTHLY_MENTION",
                floor_area_m2=size,
            )
        )
    rows = assess_leads(result, profile, "")
    heads, _ = shortlists(rows, citywide=True, min_m2=None, priorities=priorities)
    assert len(heads) == 2 and heads[0].title == first


def test_unverified_commute_neither_drops_nor_promotes_a_listing():
    from app.research_geo import Point
    from app.research_pilot import assess_leads, shortlists

    rows = [
        Lead(
            title=str(n),
            source="fixture",
            url=f"https://example.org/{n}",
            price_quote="",
            rent_vnd=3_000_000 + n,
            evidence="MONTHLY_MENTION",
        )
        for n in range(7)
    ]
    profile = {"items": {"commute.max": {"state": "KNOWN", "value": 20, "strength": "HARD"}}}
    pin = Point(lat=21.02, lon=105.82)
    for pinned in (set(), {1, 3, 5, 6}, set(range(7))):
        candidates = [
            row.model_copy(update={"published_point": pin if n in pinned else None})
            for n, row in enumerate(rows)
        ]
        assessed = assess_leads(candidates, profile, "")
        heads, _ = shortlists(assessed, citywide=False, min_m2=None)
        assert [row.url for row in heads] == [row.url for row in rows[:5]]
        assert all(
            any(g.field == "commute.max" and g.status == "UNKNOWN" for g in row.criteria_gaps)
            for row in heads
        )


async def test_structured_amenities_require_boolean_evidence_on_matched_rental_unit():
    from app.research_pilot import assess_leads, check_detail

    row = Lead(
        title="Tin",
        url="https://trohanoi.com/ha-noi/test/tin",
        source="Trọ Hà Nội",
        price_quote="3 triệu/tháng",
        rent_vnd=3_000_000,
    )

    def feature(name, value):
        return {"@type": "LocationFeatureSpecification", "name": name, "value": value}

    # The shape and labels are from the publisher's subject. Extra test entries exercise conflicts.
    subject = {
        "@type": "RealEstateListing",
        "url": row.url,
        "about": {
            "@type": "Accommodation",
            "address": {
                "@type": "PostalAddress",
                "addressCountry": "VN",
                "addressRegion": "Hà Nội",
                "streetAddress": "ngõ 32 chùa hà",
                "addressLocality": "Phường Cầu Giấy, Cầu Giấy",
            },
            "amenityFeature": [
                feature("Điều hòa", True),
                feature("Không chung chủ", True),
                feature("WC riêng", True),
                feature("WC riêng", False),
                feature("Thang máy", "false"),
            ],
        },
    }
    body = f'<script type="application/ld+json">{json.dumps(subject)}</script>'
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text=body))
    ) as client:
        checked = await check_detail(client, row)
    items = {
        key: {"state": "KNOWN", "value": value, "strength": "SOFT"}
        for key, value in {
            "location.area": "Cầu Giấy",
            "amenities.air_conditioning": True,
            "amenities.private_bathroom": True,
            "amenities.elevator": True,
            "living_rules.owner_shared": True,
        }.items()
    }
    gaps = {
        g.field: g for g in assess_leads([checked], {"items": items}, "Cầu Giấy")[0].criteria_gaps
    }
    assert {k: g.status for k, g in gaps.items()} == {
        "amenities.private_bathroom": "UNKNOWN",
        "amenities.elevator": "UNKNOWN",
        "living_rules.owner_shared": "DIFFERS",
    }
    assert not gaps["living_rules.owner_shared"].observed
    assert checked.amenity_facts["amenities.air_conditioning"].name == "Điều hòa"


def test_replay_locality_levels_from_80_blind_hanoi_observations():
    """Replay the locality column only, conditioning on a verified Hanoi PostalAddress region."""
    from collections import Counter
    from pathlib import Path

    from app.publisher_locality import compare_locality

    directory = Path(__file__).resolve().parents[2] / "reports" / "f02-blind-hanoi"
    cases = json.loads((directory / "protocol.json").read_text("utf8"))["cases"]
    outcomes = Counter()
    for path in directory.glob("judgments-*.jsonl"):
        for line in path.read_text("utf8").splitlines():
            row = json.loads(line)
            requested = cases[row["case"]]["district"]
            locality = row["published_locality"]
            verdict, _ = compare_locality(requested, locality, "Hà Nội", None)
            outcomes[(row["district"], verdict)] += 1
            if verdict == "PASS":
                # Same observation under a different district requirement, with no street evidence.
                outside = "Quận " + next(
                    c["district"] for c in cases.values() if c["district"] != requested
                )
                assert compare_locality(outside, locality, "Hà Nội", None)[0] == "DIFFERS"
            assert compare_locality(requested, locality, None, None)[0] == "UNKNOWN"
    assert outcomes == {("PASS", "PASS"): 75, ("PASS", "UNKNOWN"): 4, ("UNKNOWN", "UNKNOWN"): 1}


@pytest.mark.parametrize(
    ("detail_district", "expected"),
    [("Nam Từ Liêm", "DIFFERS"), ("Cầu Giấy", "UNKNOWN"), (None, "UNKNOWN")],
)
@pytest.mark.parametrize("price", [3_000_000, 3_500_000])
async def test_eno_compares_typed_district_on_consistent_active_detail(
    detail_district, expected, price
):
    from app.research_pilot import assess_leads

    card = {
        "id": "unit",
        "title": "Phố Cầu Giấy",
        "url": "https://eno.vn/listings/unit",
        "price": 3_000_000,
        "price_unit": "VND/month",
        "subcategory": "room-rental",
        "listing_type": "rent",
        "district": "Nam Từ Liêm",
        "city": "Ha Noi",
    }

    def fetch(req):
        name = json.loads(req.content)["params"]["name"]
        result = (
            {"listings": [card]}
            if name == "search_listings"
            else {
                "listing": {
                    **card,
                    "district": detail_district,
                    "price": price,
                    "status": "active",
                }
            }
        )
        return httpx.Response(200, json={"result": {"structuredContent": result}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        _, rows = await read_eno(client, None, "Cầu Giấy")
    doc = {"items": {"location.area": {"value": "Cầu Giấy", "state": "KNOWN", "strength": "HARD"}}}
    assert assess_leads(rows, doc, "Cầu Giấy")[0].criteria_gaps[0].status == expected


def test_unqualified_area_does_not_exclude_a_namesake_ward():
    from app.publisher_locality import compare_locality

    location = ("Phường Cầu Giấy, Nam Từ Liêm", "Hà Nội", "Phố A")
    assert compare_locality("Cầu Giấy", *location)[0] == "UNKNOWN"
    assert compare_locality("Quận Cầu Giấy", *location)[0] == "DIFFERS"
    assert compare_locality("Phường Cầu Giấy", *location)[0] == "PASS"
