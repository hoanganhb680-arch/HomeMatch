"""Metamorphic cases for the chat -> listing boundary. No network or provider keys."""

import json
from datetime import UTC, datetime

import httpx
import pytest

from app.chat_research import resolve_search_turn
from app.gemini_wire import GeminiReply
from app.listing_evidence import Lead, price_observation
from app.research_helprent import PublicCard, observation
from app.research_pilot import assess_leads, discover, shortlists

ENGINES = ("baseline", "round_robin", "adaptive")


def known(value, strength="HARD"):
    return {"state": "KNOWN", "value": value, "strength": strength}


def serve(monkeypatch, cities, *, description="3 triệu/tháng", campus=None):
    client = httpx.AsyncClient
    calls = []
    items = {
        str(i): {
            "id": str(i),
            "title": "Room",
            "url": f"https://eno.vn/listings/{i}",
            "city": city,
            "district": "Quận Mẫu",
            "listing_type": "rent",
            "subcategory": "room-rental",
            "price": 3000000,
            "price_unit": "VND/month",
            "status": "active",
            "description": description,
        }
        for i, city in enumerate(cities)
    }

    def respond(request):
        if request.method == "POST":
            p = json.loads(request.content)["params"]
            args = p["arguments"]
            calls.append(args)
            data = (
                {"listing": items[args["id"]]}
                if "id" in args
                else {"listings": list(items.values())}
            )
            return httpx.Response(200, json={"result": {"structuredContent": data}})
        calls.append(request.url.host)
        if request.url.path == "/api/" and campus:
            return httpx.Response(
                200,
                json={
                    "features": [
                        {
                            "properties": {"name": campus, "city": cities[-1], "countrycode": "VN"},
                            "geometry": {"type": "Point", "coordinates": [106, 10]},
                        }
                    ]
                },
            )
        if request.url.host == "helprentdanang.com":
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, text="<main></main>")

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond))
    )
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    return calls


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize(
    "area,city",
    [("TP. Đà Nẵng", "Đà Nẵng"), ("Hải Phòng", "Hải Phòng"), ("Thành phố Cần Thơ", "Cần Thơ")],
)
async def test_geography_is_independent_of_publisher_flags(monkeypatch, engine, area, city):
    calls = serve(monkeypatch, ["Hà Nội", city])
    for enabled in ("0", "1"):
        monkeypatch.setenv("F02_CANTHOLAND_LOCAL_REFERENCES", enabled)
        report = await discover(
            None, area, document={"items": {"location.area": known(area)}}, engine=engine
        )
        assert [r.published_region for r in report["leads"]] == [city]
        assert report["leads"][0].criteria_findings[0].status == "PASS"
        assert not report["uncertain"]
        assert {"id": "0"} not in calls
        if city == "Đà Nẵng":
            assert "helprentdanang.com" in calls


@pytest.mark.parametrize("engine", ENGINES)
async def test_wrong_hit_does_not_suppress_landmark_resolution(monkeypatch, engine):
    campus = "Một trường đại học"
    serve(monkeypatch, ["Hà Nội", "Hải Phòng"], campus=campus)
    r = await discover(
        None,
        campus,
        document={"items": {"location.anchor": known(campus)}},
        engine=engine,
        ablate="geo" if engine != "baseline" else None,
    )
    assert [x.published_region for x in r["leads"]] == ["Hải Phòng"]
    assert r["leads"][0].criteria_findings[0].status == "UNKNOWN"


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("strength", ["SOFT", "HARD"])
async def test_optional_type_never_eliminates_other_types(monkeypatch, engine, strength):
    calls = serve(monkeypatch, ["Hải Phòng"])
    doc = {
        "items": {
            "location.area": known("Hải Phòng"),
            "property_type": known(["APARTMENT"], strength),
        }
    }
    report = await discover(None, "Hải Phòng", document=doc, engine=engine)
    args = next(c for c in calls if isinstance(c, dict) and "category" in c)
    assert args.get("subcategory") == ("apartment-rental" if strength == "HARD" else None)
    assert len(report["leads"]) == int(strength == "SOFT")


@pytest.mark.parametrize("engine", ENGINES)
async def test_same_partly_verified_candidate_in_all_top_lists(monkeypatch, engine):
    serve(monkeypatch, ["Huế"], description="Phòng có ban công")
    report = await discover(
        None,
        "Huế",
        document={
            "items": {
                "location.area": known("Huế"),
                "budget.max": known(4000000),
                "budget.cost_scope": known("RENT_ONLY"),
            }
        },
        engine=engine,
    )
    (row,) = report["leads"]
    assert not report["uncertain"]
    assert {f.field for f in row.criteria_gaps} == {"budget.max", "budget.cost_scope"}


@pytest.mark.parametrize(
    "body,valid",
    [
        ("Mỗi người đóng 3 triệu/tháng", False),
        ("3 triệu/tháng cho mỗi người", False),
        ("3 triệu/tháng chỉ áp dụng tháng đầu", False),
        ("3 triệu/tháng/người", False),
        ("Tiền thuê 3 triệu/tháng. Cọc 6 triệu.", True),
        ("Giá thuê: 3 triệu/tháng. Phí: 150k/tháng.", True),
        ("3 triệu/tháng. 4 triệu/tháng.", False),
    ],
)
def test_scope_and_charge_roles_before_hard_budget(body, valid):
    row = Lead(
        title="Phòng",
        url="https://example.org",
        source="test",
        observed_at=datetime.now(UTC),
        price_quote="3000000",
        rent_vnd=3000000,
        **price_observation(body, 3000000),
    )
    doc = {"items": {"budget.max": known(4000000), "budget.cost_scope": known("RENT_ONLY")}}
    rows = assess_leads([row], doc, None)
    assert {f.status for f in rows[0].criteria_findings} == ({"PASS"} if valid else {"UNKNOWN"})
    assert bool(shortlists(rows, citywide=False, min_m2=None)[0]) == valid


@pytest.mark.parametrize(
    "description,valid",
    [("Điện 4.000 đ/kWh", True), ("Cọc 6 triệu", True), ("3 triệu/tháng cho mỗi người", False)],
)
def test_structured_monthly_rent_is_separate_from_extra_costs(description, valid):
    card = PublicCard(
        slug="u",
        url="https://helprentdanang.com/danang/rentals/apartment/u/",
        city="Da Nang",
        city_slug="danang",
        district="Son Tra",
        type="apartment",
        term="long",
        currency="VND",
        price_month=3000000,
    )
    row = observation(card, dict(card.model_dump(), description=description))
    assert (row.evidence == "MONTHLY_MENTION") == valid
    assert not row.conflicting_fields


def test_wait_never_silently_loses_its_question():
    state = {"pending_search": {"request_run_id": "start", "waiting_for": "budget.max"}}
    profile = {"profile": {"items": {"budget.max": known(4000000)}}}
    reply = GeminiReply(search_decision="CONTINUE", reply_text="OK").envelope(["Bốn triệu"])
    visible, pending, dispatch = resolve_search_turn(
        state, reply, profile, "next", question_proposed=True
    )
    assert not dispatch
    assert visible.reply_text != reply.reply_text
    assert not pending or pending.get("interrupted")


@pytest.mark.parametrize(
    "query,region,district,expected",
    [
        ("Sơn Trà, TP. Đà Nẵng", "Da Nang", "Son Tra", "PASS"),
        ("Sơn Trà, TP. Đà Nẵng", "Hà Nội", "Son Tra", "DIFFERS"),
        ("Quận Lê Chân, Hải Phòng", "Hải Phòng", "Kiến An", "DIFFERS"),
        ("Phường A, Huế", "Huế", "Quận Mẫu", "UNKNOWN"),
    ],
)
def test_region_qualifier_does_not_replace_the_locality(query, region, district, expected):
    from app.publisher_locality import compare_locality

    assert compare_locality(query, None, region, None, typed_district=district)[0] == expected


@pytest.mark.parametrize("types", [[], ["ROOM", "APARTMENT"]])
async def test_multiple_authorized_catalogs(monkeypatch, types):
    from app.research_cantho_land import ORIGIN, read_cantho_land

    paths = []

    class Reads:
        async def request(self, kind, method, url, **kw):
            paths.append(url)
            index = f"- [Room]({ORIGIN}/phong-tro/)\n- [Apartment]({ORIGIN}/loai-san-pham/can-ho-chung-cu/)"
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                text=index
                if url.endswith(".txt")
                else '<div id="properties_module_section"></div>',
            )

    await read_cantho_land(
        Reads(), None, "Cần Thơ", {"items": {"property_type": known(types)} if types else {}}
    )
    assert set(paths) == {
        ORIGIN + "/llms.txt",
        ORIGIN + "/phong-tro/",
        ORIGIN + "/loai-san-pham/can-ho-chung-cu/",
    }


@pytest.mark.parametrize("engine", ENGINES)
async def test_empty_scope_explores_national_supply_without_implicitly_picking_a_city(
    monkeypatch, engine
):
    calls = serve(monkeypatch, ["Khánh Hòa", "Bắc Ninh"])
    report = await discover(None, "", document={"items": {}}, engine=engine)
    assert {r.published_region for r in report["leads"]} == {"Khánh Hòa", "Bắc Ninh"}
    assert not [call for call in calls if isinstance(call, str)]
    assert all("province" not in c for c in calls if isinstance(c, dict))


async def test_unresolved_campus_cannot_be_proven_by_arbitrary_eno_hit(monkeypatch):
    serve(monkeypatch, ["Hà Nội"])
    report = await discover(
        None, "A campus", document={"items": {"location.anchor": known("A campus")}}
    )
    assert not report["leads"]


@pytest.mark.parametrize("field", ["location.area", "budget.max"])
def test_suppressed_clarification_cannot_launch_a_job_from_an_empty_profile(field):
    state = {"pending_search": {"request_run_id": "start", "waiting_for": field}}
    reply = GeminiReply(search_decision="CONTINUE", reply_text="OK").envelope(["Xem luôn"])
    answer, pending, dispatch = resolve_search_turn(
        state, reply, {"profile": {"items": {}}}, "next", question_proposed=True
    )
    assert not dispatch and pending.get("interrupted")
    assert answer.reply_text != reply.reply_text


async def test_batch_publisher_mixed_success_is_partial(monkeypatch):
    from app.research_reads import PublisherReads
    from app.research_scheduler import Action, Search

    def serve(req):
        if req.url.path == "/ok":
            return httpx.Response(200)
        return httpx.Response(503)

    async def execute(action, reads):
        await reads.get("https://example.org/ok")
        await reads.get("https://example.org/error")
        return {"actions": [], "remove": [], "rows": [], "count": 2, "locator": None, "pages": []}

    s = Search(None, "", {"items": {}}, "baseline", None, None)
    monkeypatch.setattr(
        s, "seed", lambda: s.enqueue(Action("page", "branch", "target", "publisher"))
    )
    monkeypatch.setattr(s, "execute", execute)
    async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as client:
        report = await s.run(PublisherReads(client, discovery_budget=2, detail_budget=2), None)
    assert report["sources"] == [{"name": "publisher", "read": 2, "status": "PARTIAL"}]
    assert report["scheduler"]["steps"][0]["status"] == "PARTIAL"
    assert len(report["publisher_actions"]) == 2


@pytest.mark.parametrize("title", ["3 triệu/tháng cho một người", "Giá từ 3 triệu/tháng"])
def test_amount_scope_from_card_cannot_be_erased_by_a_bare_detail_price(title):
    from bs4 import BeautifulSoup

    from app.research_pilot import portal_observation

    card = Lead(
        source="test",
        title=title,
        url="https://example.org",
        price_quote="3 triệu/tháng",
        rent_vnd=3000000,
    )
    page = BeautifulSoup('<p class="detail-copy">3 triệu/tháng</p>', "html.parser")
    row = portal_observation(page, {}, card)
    assert row.evidence == "UNCERTAIN_DETAIL"


@pytest.mark.parametrize(
    "basis,expected", [("TOTAL_COST", "tổng chi phí"), ("RENT_ONLY", "tiền thuê")]
)
def test_handoff_summary_keeps_inherited_ceiling_scope_when_local_target_is_different(
    basis, expected
):
    from app.domain import effective_items

    other = "RENT_ONLY" if basis == "TOTAL_COST" else "TOTAL_COST"
    items = effective_items(
        {"budget.max": known(5100000), "budget.cost_scope": known(basis)},
        {
            "budget.target": known(4200000, "SOFT"),
            "budget.cost_scope": {**known(other), "bound_amounts": ["budget.target"]},
        },
    )
    reply = GeminiReply(
        search_decision="SEARCH_NOW",
        reply_text="OK",
        listing_request_quote="Tìm luôn",
        search_evidence_segment=1,
    ).envelope(["Tìm luôn"])
    answer, _, dispatch = resolve_search_turn({}, reply, {"profile": {"items": items}}, "run")
    assert dispatch and expected + " tối đa 5.100.000" in answer.reply_text
