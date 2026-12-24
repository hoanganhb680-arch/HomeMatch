import json
from types import SimpleNamespace

import httpx
import pytest

from app.chat_research import visible_research
from app.research_pilot import assess_leads, form_search_document
from app.research_reads import PublisherReads
from app.research_scheduler import Search


def known(value):
    return {"state": "KNOWN", "value": value, "strength": "HARD"}


async def replay(body, *, price="2–6 triệu/tháng", items=None, title="Studios", engine="adaptive"):
    def respond(req):
        if req.method == "POST":
            return httpx.Response(200, json={"result": {"structuredContent": {"listings": []}}})
        if req.url.path == "/ha-noi":
            return httpx.Response(
                200,
                text=f'<article class="listing"><h3><a href="/ha-noi/a/unit">{title}</a></h3><span class="ink-price-value">{price}</span></article>',
            )
        return httpx.Response(200, text=f'<p class="detail-copy">{body}</p>')

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        search = Search(None, "Hà Nội", {"items": items or {}}, engine, None, None)
        return await search.run(PublisherReads(client, discovery_budget=3, detail_budget=5), None)


@pytest.mark.parametrize("engine", ["baseline", "adaptive", "round_robin"])
async def test_multi_offer_stays_bound_and_keeps_source(engine):
    rows = [
        "B11 | 16 m² | 2,4 triệu/tháng",
        "B12 | 24 m² | 4,1 triệu/tháng",
        "A22 | 26 m² | 3,8 triệu/tháng",
    ]
    items = {
        "floor_area.min": known(21),
        "budget.max": known(4200000),
        "budget.cost_scope": known("RENT_ONLY"),
    }
    seen = []
    for lines in (rows, rows[::-1]):
        report = await replay("<br>".join(lines), items=items, engine=engine)
        leads = report["leads"]
        assert len(leads) == 2
        assert len({r.url for r in leads}) == 1
        assert len({r.offer_id for r in leads}) == 2
        assert {r.room_code: (r.rent_vnd, r.floor_area_m2) for r in leads} == {
            "B12": (4100000, 24),
            "A22": (3800000, 26),
        }
        for r in leads:
            assert r.match_group == "MATCHES_LISTING" and r.availability == "UNCONFIRMED"
            assert r.physical_unit is None
            assert all(r.room_code in f.excerpt for f in r.criteria_findings if f.status == "PASS")
        seen.append([r.offer_id for r in leads])
    assert seen[0] == seen[1]


@pytest.mark.parametrize(
    "body",
    [
        "P21 18 m² 3 triệu/tháng<br>P22 26 m² 5 triệu/tháng",
        "18–26 m² 3–5 triệu/tháng",
        "P21 23 m² 3 triệu/người/tháng<br>P22 19 m² 5 triệu/tháng",
        "A10 24 m² 3 triệu/tháng<br>A10 26 m² 5 triệu/tháng",
        "P21 23 m² 3 triệu/tháng<br>P22 19 m² 5 triệu/tháng<br>Giá khác: 8 triệu/tháng",
    ],
)
async def test_no_frankenstein_or_ambiguous_pass(body):
    report = await replay(
        body,
        items={
            "floor_area.min": known(21),
            "budget.max": known(4000000),
            "budget.cost_scope": known("RENT_ONLY"),
        },
    )
    assert not report["leads"]
    assert report["activity"]["detail"] == 1


async def test_total_lower_bound_and_form_cap_are_separate():
    items = {
        "occupant_count": known(2),
        "budget.max": known(3600000),
        "budget.cost_scope": known("TOTAL_COST"),
    }
    saved = {"items": items}
    body = (
        "A12 22 m² 3,5 triệu/tháng + 80k/người/tháng<br>A13 23 m² 3 triệu/tháng + 50k/phòng/tháng"
    )
    report = await replay(body, items=items)
    assert len(report["leads"]) == 1
    lead = report["leads"][0]
    assert lead.monthly_min_vnd == 3050000 and lead.match_group == "NEEDS_VERIFICATION"
    assert next(g for g in lead.criteria_gaps if g.field == "budget.max").reason == "TOTAL_COST"
    doc = form_search_document(saved, max_rent_vnd=2600000)
    assessed = assess_leads([lead], doc, None)[0]
    assert {
        f.field: f.status for f in assessed.criteria_findings if f.field.startswith("budget.")
    } == {"budget.max": "DIFFERS", "budget.total_max": "UNKNOWN", "budget.cost_scope": "UNKNOWN"}
    assert saved["items"]["budget.max"]["value"] == 3600000


async def test_single_label_area_and_monthly_cost_do_not_inherit_title_only():
    for body, expected in [
        ("4 triệu/tháng<br>Diện tích: 24 m²", 24),
        ("4 triệu/tháng", None),
        ("4 triệu/tháng<br>Diện tích: 20 m²", None),
    ]:
        result = await replay(
            body, price="4 triệu/tháng", title="Studio 24 m²", items={"floor_area.min": known(22)}
        )
        lead = result["leads"][0]
        assert lead.floor_area_m2 == expected
        if "20 m" in body:
            assert "floor_area.min" in lead.conflicting_fields


async def test_cursor_fresh_page_preserves_type_and_does_not_loop():
    sent = []

    def respond(req):
        args = json.loads(req.content)["params"]["arguments"]
        sent.append(args)
        return httpx.Response(
            200,
            json={
                "result": {
                    "structuredContent": {"listings": [], "next_offset": 20, "capped": False}
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        search = Search(
            4000000,
            "Hồ Chí Minh",
            {"items": {"property_type": known(["ROOM"])}},
            "adaptive",
            None,
            None,
        )
        result = await search.run(PublisherReads(client, discovery_budget=5, detail_budget=2), None)
    assert [p.get("offset", 0) for p in sent] == [0, 20]
    assert all(p["subcategory"] == "room-rental" and p["price_max"] == 4000000 for p in sent)
    assert result["incomplete"] and result["stop_reason"] == "CURSOR_STALLED"


def test_public_projection_never_exposes_internal_trace():
    job = SimpleNamespace(
        status="COMPLETED",
        expires_at=None,
        versions={},
        report={
            "leads": [],
            "publisher_actions": [{"key": "secret"}],
            "scheduler": {"steps": []},
            "observations": {"raw": "test"},
            "future_private": 1,
        },
    )
    assert visible_research(job, {}) == {"status": "COMPLETED", "leads": []}


def test_read_policy_uses_card_measurements_as_hints_only():
    from app.listing_evidence import Lead
    from app.research_scheduler import Action

    s = Search(None, "", {"items": {"floor_area.min": known(25)}}, "adaptive", None, None)
    for url, title in [("a", "Studio 12 m²"), ("b", "Studio 33 m²")]:
        s.rows[url] = Lead(
            title=title, url=url, rent_vnd=3000000, source="fixture", price_quote="3 triệu/tháng"
        )
        s.enqueue(Action("portal_detail", "local", url, "fixture", "detail"))
    assert s.snapshot()[0]["leads"] == []
    chosen = s.choose({"detail": 1})
    assert chosen.target == "b" and s.rows["b"].floor_area_m2 is None


def test_compile_form_and_chat_share_caps_but_keep_distinct_cost_scopes():
    from app.research_plan import compile_search

    profile = {
        "profile": {
            "items": {
                "budget.max": known(4000000),
                "budget.cost_scope": known("TOTAL_COST"),
                "location.anchor": known("Institute"),
                "location.area": known("City"),
            }
        }
    }
    for origin in ["LEGACY", "CHAT", "FORM", "A2A"]:
        result = compile_search(profile, origin, {})
        assert result.area == "City" and result.anchor == "Institute" and result.ceiling == 4000000
        assert result.document == profile["profile"]
    form = compile_search(profile, "FORM", {"max_rent_vnd": 5000000})
    assert form.ceiling == 4000000
    assert form.document["items"]["budget.max"]["value"] == 5000000
    assert form.document["items"]["budget.total_max"]["value"] == 4000000


def test_empty_scope_and_aggregate_area_do_not_become_positive():
    from app.research_offers import area_evidence

    assert not area_evidence("Area: 21 m²", "18–21 m²")
    assert not area_evidence("Area: 21 m²", "Studio 21 m²\n21 m²")
    assert not area_evidence("Area: 21 m²", "Studio 21 m²").get("conflicting_fields")


async def test_published_monthly_does_not_confirm_unit_or_transfer_ambiguous_price():
    from bs4 import BeautifulSoup

    from app.listing_evidence import Lead
    from app.research_pilot import portal_observation

    row = Lead(
        title="Studio",
        url="https://example.org/a",
        price_quote="3 triệu/tháng",
        rent_vnd=3000000,
        source="test",
    )
    spec = {"unitCode": "MON", "price": 3000000, "priceCurrency": "VND"}
    subject = {"offers": {"price": 3000000, "priceCurrency": "VND", "priceSpecification": spec}}
    page = BeautifulSoup(
        '<p class="detail-copy">A price table was not supplied.</p>', "html.parser"
    )
    result = portal_observation(page, subject, row)
    assert result.published_monthly_vnd == 3000000 and result.evidence != "MONTHLY_MENTION"
    spec["unitCode"] = "DAY"
    assert portal_observation(page, subject, row).published_monthly_vnd is None


def test_list_area_typography_and_negative_measurements():
    from app.research_offers import area_evidence

    assert area_evidence("- Diện tích: 33m².", "Studio 33M²")["floor_area_m2"] == 33
    assert not area_evidence("- Diện tích: -33m².", "Studio 33M²")
    assert not area_evidence("Area: 33 m²", "Studio 29–33M²")
    assert (
        "floor_area.min"
        in area_evidence("Area: 33 m²", "Studio 33 m², 45 m²")["conflicting_fields"]
    )


@pytest.mark.parametrize("engine", ["baseline", "adaptive", "round_robin"])
async def test_next_page_waits_if_current_cards_fill_remaining_budget(engine):
    calls = []

    def respond(req):
        args = json.loads(req.content)["params"]["arguments"]
        calls.append(args)
        card = {
            "id": "uid",
            "url": "https://eno.vn/listings/uid",
            "title": "Studio",
            "listing_type": "rent",
            "price": 3000000,
            "price_unit": "VND/month",
            "subcategory": "apartment-rental",
            "district": "District",
            "city": "Hồ Chí Minh",
        }
        payload = (
            {"listing": dict(card, status="active", description="3 triệu/tháng")}
            if "id" in args
            else {"listings": [card], "next_offset": 20}
        )
        return httpx.Response(200, json={"result": {"structuredContent": payload}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await Search(None, "Hồ Chí Minh", {"items": {}}, engine, None, None).run(
            PublisherReads(client, discovery_budget=5, detail_budget=1), None
        )
    assert len(calls) == 2 and calls[-1] == {"id": "uid"}
    assert result["leads"][0].rent_vnd == 3000000


def test_range_must_bind_to_area_instead_of_an_unrelated_number():
    from app.research_offers import area_evidence

    body = "• Area: 31 m²"
    assert area_evidence(body, "Studio 31 m² · 2-4 people")["floor_area_m2"] == 31
    assert not area_evidence(body, "Studio 23-31 m²")
    assert not area_evidence(body, "Studio 31 m² – 36 m²").get("floor_area_m2")
    assert not area_evidence(body, "Studio ~31 m²")


def test_hard_evidence_precedes_price_certainty_when_price_is_not_required():
    from datetime import UTC, datetime

    from app.listing_evidence import Lead
    from app.research_ranking import shortlists

    base = Lead(
        title="Studio",
        url="https://example.com/a",
        price_quote="3 triệu",
        rent_vnd=3000000,
        source="test",
        observed_at=datetime.now(UTC),
        evidence="MONTHLY_MENTION",
    )
    rows = [base.model_copy(update={"url": f"https://example.com/{i}"}) for i in range(5)]
    rows.append(base.model_copy(update={"evidence": "UNCERTAIN_DETAIL", "floor_area_m2": 25}))
    doc = {"items": {"floor_area.min": known(20)}}
    top, rest = shortlists(assess_leads(rows, doc, None), citywide=False, min_m2=20)
    assert top[0].url == base.url and top[0].match_group == "MATCHES_LISTING"
    assert len(top) == 5 and not rest


def test_inconsistent_fees_or_property_on_same_room_do_not_silently_resolve():
    from app.listing_evidence import Lead
    from app.research_identity import consolidate

    row = Lead(
        title="X",
        url="https://example.com/a",
        price_quote="3 triệu",
        rent_vnd=3000000,
        publication_id="pub",
        room_code="A1",
        source="test",
        room_fee_vnd=200000,
        published_property_type="ROOM",
        property_type_locator="type",
        evidence="MONTHLY_MENTION",
    )
    other = row.model_copy(update={"room_fee_vnd": 600000, "published_property_type": "APARTMENT"})
    for order in [[row, other], [other, row]]:
        result = consolidate(order)[0]
        assert "property_type" in result.conflicting_fields
        doc = {"items": {"budget.max": known(3300000), "budget.cost_scope": known("TOTAL_COST")}}
        assessed = assess_leads([result], doc, None)[0]
        assert assessed.match_group == "NEEDS_VERIFICATION"
        assert assessed.monthly_min_vnd == 3000000
        assert (
            next(f for f in assessed.criteria_findings if f.field == "budget.max").status
            == "CONFLICT"
        )
