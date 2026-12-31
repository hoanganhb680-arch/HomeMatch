from collections import Counter

import httpx
import pytest

from app import research_pilot as pilot


def card(area, n):
    return (
        f'<article class="listing"><h3><a href="/ha-noi/{area}/room-{n}">Room {n}</a>'
        '</h3><span class="ink-price-value">2 triệu/tháng</span></article>'
    )


def route(request):
    path = request.url.path
    if path == "/khu-vuc":
        return httpx.Response(
            200,
            text='<main><div class="directory"><a href="/ha-noi/alpha">Alpha</a>'
            '<a href="https://outside.invalid/beta">Beta</a></div></main>',
        )
    if path in ("/ha-noi", "/ha-noi/alpha"):
        slug = "alpha" if path.endswith("alpha") else "wide"
        return httpx.Response(200, text="".join(card(slug, n) for n in range(28)))
    if path.startswith("/ha-noi/"):
        text = '<p class="detail-copy">2 triệu/tháng</p>' if "/alpha/" in path else ""
        return httpx.Response(200, text=text)
    if path == "/api/mcp/search":
        return httpx.Response(200, json={"result": {"structuredContent": {"listings": []}}})
    raise AssertionError(f"unexpected request: {request.url}")


async def run_arm(monkeypatch, engine, transport=route):
    sent = []
    client = httpx.AsyncClient

    def observe(request):
        sent.append((request.method, str(request.url), request.content))
        return transport(request)

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client(**{**kwargs, "transport": httpx.MockTransport(observe)}),
    )
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    doc = {
        "items": {
            "budget.max": {
                "state": "KNOWN",
                "value": 3000000,
                "strength": "HARD",
                "cost_scope": "RENT_ONLY",
            }
        },
        "unresolved_notes": [],
    }
    report = await pilot.discover(3000000, "Alpha", document=doc, engine=engine)
    return report, sent


@pytest.mark.parametrize("engine", ["round_robin", "adaptive"])
async def test_scoped_scheduler_respects_budget_without_citywide_fallback(monkeypatch, engine):
    report, wire = await run_arm(monkeypatch, engine)
    actions = report["publisher_actions"]
    assert len(wire) == len(actions) == len(set(wire))
    assert Counter(a["kind"] for a in actions) == {"detail": 20, "discovery": 4}
    assert all("/ha-noi/alpha/" in a["url"] for a in actions if a["kind"] == "detail")
    assert not any(url == pilot.PORTAL + "/ha-noi" for _, url, _ in wire)
    assert report["leads"] and all(r.evidence == "MONTHLY_MENTION" for r in report["leads"])
    assert report["scheduler"]["stop_reason"] == "BUDGET_EXHAUSTED"
    assert sum(step["new_qualified_rooms"] for step in report["scheduler"]["steps"]) == 0
    assert all(a["branch"] for a in actions)


@pytest.mark.parametrize("engine", ["baseline", "round_robin", "adaptive"])
@pytest.mark.parametrize("area", ["Đà Nẵng", "Phủ Lý"])
async def test_all_engines_search_supplied_area_and_exclude_unscoped_portal_cards(
    monkeypatch, engine, area
):
    import json

    queries = []
    advertisement = {
        "id": "rental-one",
        "url": "https://eno.vn/listings/rental-one",
        "title": "Căn hộ",
        "price": 3_000_000,
        "subcategory": "apartment-rental",
        "listing_type": "rent",
        "price_unit": "VND/month",
        "status": "active",
        "description": "Giá thuê 3.000.000 đồng/tháng",
        "city": area,
        "district": "Khu A",
    }

    def respond(request):
        if request.url.host == "eno.vn":
            call = json.loads(request.content)["params"]
            queries.append(call)
            if call["name"] == "search_listings":
                assert call["arguments"]["province"] == area
                payload = {"listings": [advertisement]}
            else:
                assert call["arguments"] == {"id": advertisement["id"]}
                payload = {"listing": advertisement}
            return httpx.Response(200, json={"result": {"structuredContent": payload}})
        if request.url.host == "helprentdanang.com":
            assert area == "Đà Nẵng"
            assert request.url.path == "/api/v1/listings/"
            assert dict(request.url.params) == {"city": "danang", "term": "long", "page_size": "10"}
            return httpx.Response(200, json={"results": [], "total": 0})
        if request.url.path == "/khu-vuc":
            return httpx.Response(200, text='<main><a href="/ha-noi/alpha">Alpha</a></main>')
        if request.url.path == "/tim-phong":
            assert request.url.params["q"] == area
            return httpx.Response(200, text=card("wide", 1))
        if request.url.path == "/ha-noi/wide/room-1":
            return httpx.Response(200, text='<p class="detail-copy">2 triệu/tháng</p>')
        pytest.fail(f"unexpected scope {request.url}")

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client(**{**kwargs, "transport": httpx.MockTransport(respond)}),
    )
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    doc = {"items": {"location.area": {"state": "KNOWN", "strength": "HARD", "value": area}}}
    report = await pilot.discover(None, area, document=doc, engine=engine)
    assert [q["name"] for q in queries] == ["search_listings", "get_listing_details"]
    assert report["area"] == area
    assert [row.url for row in report["leads"]] == [advertisement["url"]]
    assert report["leads"][0].criteria_findings[0].status == "PASS"
    assert not report["uncertain"]


def test_adaptive_samples_detail_per_branch_before_using_historical_yield():
    from app.research_scheduler import Action, Search

    search = Search(None, "", {"items": {}}, "adaptive", None, None)
    for name in ("wide", "scoped"):
        search.enqueue(Action("detail", name, name, "source", "detail"))
    search.stats["wide"].update(turns=2, detail=1, resolved=2, cost=2)
    search.stats["scoped"].update(turns=1, cost=1)
    assert search.choose({"detail": 10}).branch == "scoped"


@pytest.mark.parametrize("engine", ["adaptive", "round_robin"])
def test_last_read_targets_a_possible_top_five_change_within_a_branch(engine):
    from app.listing_evidence import Lead
    from app.research_scheduler import Action, Search

    profile = {"items": {"floor_area.min": {"state": "KNOWN", "value": 25, "strength": "HARD"}}}
    search = Search(None, "", profile, engine, None, None)

    def add(name, price, size, confirmed):
        url = "https://example.org/" + name
        search.rows[url] = Lead(
            title=name,
            url=url,
            source="test",
            rent_vnd=price,
            price_quote=str(price),
            floor_area_m2=size,
            evidence="MONTHLY_MENTION" if confirmed else "CARD_ONLY",
        )
        return url

    for n in range(5):
        add(str(n), 3_000_000 + n, 27, True)
    fails = add("fails", 1_000_000, 20, False)
    behind = add("too-far-back", 6_000_000, 28, False)
    contender = add("contender", 2_000_000, 27, False)
    for url in (fails, behind, contender):
        search.enqueue(Action("portal_detail", "same", url, "test", "detail"))
    before = search.snapshot()[0]["leads"]
    selected = search.choose({"detail": 1, "discovery": 0})
    assert selected.target == (contender if engine == "adaptive" else fails)
    assert search.rows[contender].evidence == "CARD_ONLY"
    assert search.snapshot()[0]["leads"] == before


def test_unit_capability_gets_first_read_without_a_publisher_name():
    from app.research_scheduler import Action, Search

    search = Search(None, "", {"items": {}}, "adaptive", None, None)
    search.enqueue(Action("page", "catalogue", "area", "unidentified"))
    inventory = Action("page", "licensed", "area-2", "any provider", unit_inventory=True)
    search.enqueue(inventory)
    assert search.choose({"discovery": 1}) == inventory


def test_later_conflict_retracts_credit_from_original_branch():
    from app.research_scheduler import Search

    search = Search(None, "", {"items": {}}, "adaptive", None, None)
    room = ("source", "workspace", "unit")
    claim = (room, "location.area")
    search.update_credit("first", {room}, {claim})
    search.update_credit("second", set(), set())
    assert search.stats["first"]["rooms"] == search.stats["first"]["resolved"] == 0
    search.update_credit("third", {room}, {claim})
    assert search.stats["third"]["rooms"] == search.stats["third"]["resolved"] == 1


async def test_failed_area_read_does_not_silently_search_wide(monkeypatch):
    def broken(request):
        if request.url.path == "/ha-noi/alpha":
            return httpx.Response(429)
        return route(request)

    report, _wire = await run_arm(monkeypatch, "adaptive", broken)
    assert not report["leads"] and not report["uncertain"]
    assert (
        next(s for s in report["sources"] if s["name"] == "Trọ Hà Nội")["status"] == "RATE_LIMITED"
    )
    assert not any(url == pilot.PORTAL + "/ha-noi" for _, url, _ in _wire)
    assert any(s["status"] == "RATE_LIMITED" for s in report["scheduler"]["steps"])
