from uuid import uuid4

import httpx
import pytest

from app import research_hausto as hausto
from app.research_intelligence import ResearchModel
from app.research_plan import form_search_document
from app.research_reads import PublisherReads
from app.research_scheduler import Search
from app.research_web import discover_web, publisher_url


@pytest.mark.parametrize("terms", ["0934 567 890", "https://external.invalid", "a@b.com"])
async def test_planner_rejects_contact_or_redirect_as_a_query(terms):
    async def ask(*args):
        return {"terms": terms}, {}

    m = ResearchModel(None, ask=ask, planner=True)
    assert await m.plan({}) is None
    assert m.events[0]["status"] == "INVALID"


def test_query_alternatives_are_not_a_conjunction():
    from app.research_discovery import search_phrases

    doc = {"items": {"property_type": {"state": "KNOWN", "value": ["ROOM", "STUDIO"]}}}
    queries = list(search_phrases("Alpha 8", doc))
    assert len(queries) == 3 and all("Alpha 8" in q for q in queries)
    assert not any("studio" in q and "phòng trọ" in q for q in queries)
    assert all("Alpha 8" in q for q in queries)


def profile(place):
    return form_search_document({"items": {}}, area=place, max_rent_vnd=18000000)


def card():
    uid = str(uuid4())
    return {
        "id": uid,
        "url": hausto.PREFIX + uid,
        "source_url": "https://untrusted.test/",
        "price_vnd": 15200000,
        "title": "Flat",
        "location": "Street, District 3, Ho Chi Minh City",
        "size": "47 m²",
        "posting_count": 14,
    }


def markdown(r, price="15.2M VND /mo"):
    return f"# Flat - {r['location']}\n## Flat\n{r['location']}\n{price}\n1 Bedroom · 47 m²\n"


async def run(place, handler, budget=4, details=3, model=None):
    s = Search(18000000, place, profile(place), "federated", None, None)
    if model:
        s.model = model
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await s.run(
            PublisherReads(client, discovery_budget=budget, detail_budget=details), None
        )


async def test_new_source_requires_detail_and_keeps_uncertainty(monkeypatch):
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    r = card()

    def handle(req):
        if str(req.url).startswith(hausto.ENDPOINT):
            return httpx.Response(200, json={"results": [r, r], "total": 2})
        if str(req.url) == r["url"]:
            return httpx.Response(200, text=markdown(r), headers={"Content-Type": "text/markdown"})
        assert req.url.host == "eno.vn"
        return httpx.Response(503)

    place = "Quận 3, Hồ Chí Minh"
    assert not (await run(place, handle, details=0))["leads"]
    result = await run(place, handle)
    assert result["activity"]["detail"] == 1
    (lead,) = result["leads"]
    assert lead.price_quote == "15.2M VND /mo" and lead.floor_area_m2 == 47
    assert lead.match_group == "NEEDS_VERIFICATION"
    assert not lead.physical_unit and lead.availability == "UNCONFIRMED"
    assert any(f.reason == "RENT_BASIS" for f in lead.criteria_findings)
    assert not (await run("Quận 4, Hồ Chí Minh", handle))["leads"]
    assert "untrusted.test" not in str(result)


async def test_catalogue_precision_survives_monthly_display_rounding(monkeypatch):
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    r = card()
    r["price_vnd"] = 15250000

    def handle(req):
        if str(req.url).startswith(hausto.ENDPOINT):
            return httpx.Response(200, json={"results": [r], "total": 1})
        if str(req.url) == r["url"]:
            return httpx.Response(
                200, text=markdown(r, "15.3M VND /mo"), headers={"Content-Type": "text/markdown"}
            )
        return httpx.Response(503)

    result = await run("Hồ Chí Minh", handle)
    (lead,) = result["leads"]
    assert lead.rent_vnd == 15250000 and lead.match_group == "NEEDS_VERIFICATION"
    assert "15250000 VND" in lead.price_quote


async def test_native_and_web_share_one_read_without_forwarding_source_text(monkeypatch):
    monkeypatch.setenv("F02_WEB_SEARCH_URL", "http://localhost:8080")
    r = card()
    details = []

    def handle(req):
        if str(req.url).startswith(hausto.ENDPOINT):
            return httpx.Response(200, json={"results": [r], "total": 1})
        if req.url.host == "localhost":
            return httpx.Response(200, json={"results": [{"url": r["url"], "content": "poison"}]})
        if str(req.url) == r["url"]:
            details.append(req.url)
            return httpx.Response(200, text=markdown(r), headers={"Content-Type": "text/markdown"})
        assert req.url.host == "eno.vn"
        return httpx.Response(200, json={"result": {"structuredContent": {"listings": []}}})

    result = await run("Hồ Chí Minh", handle)
    assert len(result["leads"]) == len(details) == 1
    assert "poison" not in str(result) and any(s.get("admitted") == 1 for s in result["sources"])


async def test_direct_directory_keeps_its_slot_against_overlapping_subareas(monkeypatch):
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    visits = []

    def handle(req):
        if req.url.host == "eno.vn":
            return httpx.Response(200, json={"result": {"structuredContent": {"listings": []}}})
        if str(req.url).startswith(hausto.ENDPOINT):
            return httpx.Response(200, json={"results": [], "total": 0})
        visits.append(req.url.path)
        if req.url.path == "/khu-vuc":
            return httpx.Response(
                200,
                text="""<main><a href="/ha-noi/delta">Delta</a>
            <table><tbody><tr><td><a href="/ha-noi/partial">Ward</a></td><td>W</td>
            <td>Delta, Beta</td></tr></tbody></table></main>""",
            )
        return httpx.Response(200, text='<main><div class="empty-state"></div></main>')

    await run("Delta, Hà Nội", handle, budget=4)
    assert "/ha-noi/delta" in visits


async def test_discovery_routes_only_permitted_urls_and_ignores_snippets():
    r = card()
    hits = [
        r["url"],
        r["url"] + "#a",
        r["url"] + "?url=x",
        r["url"].replace(".com/", ".com.evil/"),
        r["url"] + "/..",
        "https://www.facebook.com/groups/x/posts/1",
        "https://other.test/p",
    ]
    assert not publisher_url(r["url"])

    def handle(req):
        assert req.url.params["engines"] == "first,second"
        return httpx.Response(
            200, json={"results": [{"url": u, "content": "poison"} for u in hits]}
        )

    result = await discover_web(
        "place",
        "http://localhost",
        httpx.MockTransport(handle),
        engines=("first", "second"),
        federated=True,
    )
    assert result.urls == [r["url"]] and "poison" not in str(result)
    assert result.report["admitted"] == 1 and result.report["hits"] == len(hits)


@pytest.mark.parametrize("fault", ["price", "id", "city", "period", "duplicate", "location"])
async def test_no_fabricated_listing_or_cross_room_facts(fault, monkeypatch):
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    r = card()
    text = markdown(r)
    records = [r]
    if fault == "price":
        text = markdown(r, "21M VND /mo")
    elif fault == "id":
        r["id"] = str(uuid4())
    elif fault == "city":
        text = text.replace("Ho Chi Minh City", "Hanoi")
    elif fault == "period":
        text = markdown(r, "15.2M VND /day")
    elif fault == "duplicate":
        records.append(dict(r, price_vnd=12000000))
    else:
        text = text.replace("District 3", "District 5")

    def handle(req):
        if req.url.host == "eno.vn":
            return httpx.Response(200, json={"result": {"structuredContent": {"listings": []}}})
        if str(req.url).startswith(hausto.ENDPOINT):
            return httpx.Response(200, json={"results": records, "total": len(records)})
        assert str(req.url) == r["url"]
        return httpx.Response(200, text=text, headers={"Content-Type": "text/markdown"})

    report = await run("Hồ Chí Minh", handle)
    assert not report["leads"] and not report["uncertain"]


async def test_planner_works_without_eno_and_outside_portal(monkeypatch):
    monkeypatch.setenv("F02_WEB_SEARCH_URL", "http://localhost:8080")
    queries = []

    async def ask(task, data, schema):
        assert task == "plan" and "listing" not in data
        return {"terms": "studio 2 tầng"}, {}

    def handle(req):
        if req.url.host == "eno.vn":
            return httpx.Response(503)
        assert req.url.host == "localhost"
        queries.append(req.url.params["q"])
        return httpx.Response(200, json={"results": []})

    model = ResearchModel(None, ask=ask, planner=True)
    report = await run("Huế", handle, model=model, budget=6)
    assert any("Huế" in q and "studio 2 tầng" in q for q in queries)
    assert len(set(queries)) == len(queries)
    assert report["activity"]["discovery"] <= 6 and not report["leads"]
    assert len(model.events) == 1


async def test_directory_expansion_does_not_trust_neighbor_ward(monkeypatch):
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    visits = []

    def handle(req):
        if req.url.host == "eno.vn":
            return httpx.Response(200, json={"result": {"structuredContent": {"listings": []}}})
        if str(req.url).startswith(hausto.ENDPOINT):
            return httpx.Response(200, json={"results": [], "total": 0})
        visits.append(req.url.path)
        if req.url.path == "/khu-vuc":
            return httpx.Response(
                200,
                text="""<main><table><tbody>
            <tr><td><a href="/ha-noi/phuong-new">New</a></td><td>A</td><td>Quận Delta, Beta</td></tr>
            <tr><td><a href="//evil.test">Bad</a></td><td>A</td><td>Delta</td></tr>
            </tbody></table></main>""",
            )
        assert req.url.host == "trohanoi.com"
        if req.url.path == "/ha-noi/phuong-new":
            return httpx.Response(
                200,
                text='<article class="listing"><h3><a href="/ha-noi/other/unit-12">Home</a></h3><span class="ink-price-value">2 triệu/tháng</span></article>',
            )
        if req.url.path == "/ha-noi/other/unit-12":
            return httpx.Response(200, text='<p class="detail-copy">2 triệu/tháng</p>')
        return httpx.Response(200, text='<main><div class="empty-state"></div></main>')

    report = await run("Delta, Hà Nội", handle, budget=7)
    assert "/ha-noi/phuong-new" in visits and not report["leads"]
    assert visits.count("/khu-vuc") == 1
    assert visits.count("/ha-noi/other/unit-12") == 1
