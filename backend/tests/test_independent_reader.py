import itertools
import json

import httpx
import pytest

from app.research_intelligence import ResearchModel
from app.research_linked import audit_schema
from app.research_local import Loopback


@pytest.fixture(autouse=True)
def enable(monkeypatch):
    monkeypatch.setenv("F02_DECISION_SUPPORT", "1")


async def test_permutation_changes_neither_model_input_nor_source_of_verdict(monkeypatch):
    docs = ["Offer A", "Offer B", "Longer unrelated offer C"]
    expected = dict(zip(docs, ["EXTRAS", "RENT", "NONE"], strict=True))
    sent = []

    async def endpoint(self, url, *, json: dict, **_):
        from json import dumps, loads

        packet = loads(json["messages"][1]["content"])
        sent.append(json)
        data = {
            k: {"relation": "SINGLE", "subject_line": 1, "exception": expected[v]}
            for k, v in packet.items()
        }
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": dumps(data)}}],
                "usage": {"total_tokens": 20},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", endpoint)
    for sequence in itertools.permutations(docs):
        data = dict(zip(["9", "2", "5"], sequence, strict=True))
        answer, _ = await Loopback(1)("local_lease_audit", data, audit_schema(tuple(data)))
        assert {data[k]: v["exception"] for k, v in answer.items()} == expected
    assert len(sent) == 6
    assert len({json.dumps(msg) for msg in sent}) == 1


def test_decision_receipt_does_not_cross_reader_versions(monkeypatch):
    key = ResearchModel.request_key
    data = {"1": "Entry"}
    for task in ("local_lease_audit", "local_rate_audit", "local_entitlement", "local_offer_state"):
        monkeypatch.setenv("F02_DECISION_READER", "0")
        original = key(task, data)
        monkeypatch.setenv("F02_DECISION_READER", "1")
        assert key(task, data) != original


def test_physical_unit_breaks_price_ties_independently_of_temporary_slot_order():
    from test_decision_support import profile, unit

    from app.research_matching import assess_leads
    from app.research_ranking import shortlists

    ids = ["a", "b", "c", "d", "e", "f"]

    def order(keys):
        rows = [
            unit(k, offer_id=str(i), url="https://example.org/inventory")
            for i, k in enumerate(keys)
        ]
        top, _ = shortlists(assess_leads(rows, profile(), None), citywide=False, min_m2=None)
        return [r.physical_unit.key for r in top]

    assert order(ids) == order(ids[::-1])


def test_identical_text_reuses_only_the_model_verdict():
    from app.research_local import stable_batch

    data = {"7": "Same description", "1": "A", "15": "Same description"}
    payload, _, mapping = stable_batch("local_lease_audit", data, audit_schema(tuple(data)))
    assert len(payload) == 2
    assert {k: payload[slot] for slot, keys in mapping.items() for k in keys} == data


@pytest.mark.parametrize("failure", ["bad_port", "ambiguous", "deadline", "unreachable"])
async def test_optional_commute_cannot_erase_completed_research(failure, monkeypatch):
    import asyncio
    import time
    from types import SimpleNamespace

    from test_decision_support import known, unit

    from app.research_matrix import enrich_commutes, matrix_endpoint
    from app.research_reads import PublisherReads

    monkeypatch.setenv("F02_PHOTON_URL", "http://photon")
    monkeypatch.setenv(
        "F02_LOCAL_MATRIX_URL",
        "http://valhalla:invalid" if failure == "bad_port" else "http://valhalla",
    )
    if failure == "bad_port":
        assert matrix_endpoint() is None
        return
    row = unit(published_point={"lat": 12, "lon": 106})
    report = {"leads": [row], "decision": {}}
    doc = {"items": {"location.anchor": known("University"), "commute.mode": known(["WALK"])}}

    def location(city):
        return {
            "geometry": {"type": "Point", "coordinates": [106.01, 12]},
            "properties": {"name": "University", "city": city},
        }

    async def reply(request):
        if failure == "deadline":
            await asyncio.sleep(0.25)
        if request.url.host == "photon":
            return httpx.Response(
                200,
                json={
                    "features": [location("Town"), location("City")]
                    if failure == "ambiguous"
                    else [location("Town")]
                },
            )
        return httpx.Response(
            200,
            json={
                "units": "kilometers",
                "sources_to_targets": [
                    [{"from_index": 0, "to_index": 0, "distance": None, "time": None}]
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        reads = PublisherReads(client, discovery_budget=2, detail_budget=0)
        if failure == "deadline":
            reads.hooks = SimpleNamespace(
                read_deadline=time.time() + 0.02,
                reserve=lambda action: 1,
                complete=lambda *args: None,
            )
        await enrich_commutes(reads, doc, report)
    assert report["leads"] == [row]
    assert (
        report["decision"]["journey"]
        == {"ambiguous": "AMBIGUOUS", "deadline": "BUDGET", "unreachable": "NO_ROUTE"}[failure]
    )
    assert failure != "deadline" or not reads.actions


def test_explanations_preserve_the_cost_basis_and_do_not_count_closed_units():
    from test_decision_support import profile, unit

    from app.research_matching import assess_leads
    from app.research_options import diagnose

    doc = profile(3600000)
    rows = assess_leads([unit(), unit("closed", availability="WITHDRAWN")], doc, None)
    result = diagnose(rows, {"summary": {"matched": 0}}, doc, None, [])
    assert result["violations"] == {"budget.max": 1} and result["withdrawn"] == 1
    assert result["cost_scope"] == "TOTAL_COST"
    assert result["alternatives"][0]["changes"] == {"budget.max": 3800000}
    result = diagnose(rows[1:], {"summary": {"matched": 0}}, doc, None, [])
    assert result["reason"] == "COVERAGE" and not result["alternatives"]


async def test_journal_omits_query_but_cache_still_separates_destinations():
    from app.research_reads import PublisherReads

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"place": request.url.params["q"]})
        )
    ) as client:
        reads = PublisherReads(client, discovery_budget=2, detail_budget=0)
        for place in ["First", "Second", "First"]:
            result = await reads.get("http://photon/api/", params={"q": place})
            assert result.json()["place"] == place
        assert [action["url"] for action in reads.actions] == ["http://photon/api/"] * 2


def test_authoritative_district_does_not_inherit_unrelated_ward_ambiguity():
    from test_decision_support import known, unit

    from app.publisher_locality import locality_regions, split_area
    from app.research_matching import assess_leads

    area = "Quận Bình Thạnh"
    assert len(locality_regions("Bình Thạnh")) > 1
    assert split_area(area)[1] == "Hồ Chí Minh"
    doc = {"items": {"location.area": known(area, strength="HARD")}}
    checked = assess_leads(
        [
            unit(published_region=region, published_district=area)
            for region in ("Hồ Chí Minh", "Đồng Tháp")
        ],
        doc,
        area,
        strict_region=True,
    )
    assert [row.match_group for row in checked] == ["MATCHES_LISTING", "EXCLUDED"]


@pytest.mark.parametrize(
    "reply",
    [
        '{"1": {}, "3": {}}',
        '{"1": {}, "2": {}, "3": {}}',
        '{"1": {"state": "BLOCKED"}, "1": {"state": "PRIVATE"}, "2": {}}',
        '{"1": {"state": "BLOCKED","state": "PRIVATE"}, "2": {}}',
    ],
)
async def test_ambiguous_or_overwritten_verdict_never_maps_back_to_an_ad(monkeypatch, reply):
    from app.research_linked import state_schema

    async def bad_reply(self, url, **_):
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": reply}}],
                "usage": {"total_tokens": 20},
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", bad_reply)
    data = {"7": "Private flat", "4": "Taken already"}
    with pytest.raises(ValueError):
        await Loopback(1)("local_offer_state", data, state_schema(tuple(data)))


def test_reader_time_is_not_replenished_by_transport_retry_or_reclaim():
    from app.research_runtime import (
        LOCAL_INFERENCE_SECONDS,
        MODEL_ATTEMPT_SECONDS,
        inference_window,
    )

    for outcome in ("UNAVAILABLE", "INVALID", "OK"):
        events = [{"status": outcome, "elapsed_ms": 6500}, {"status": "STARTED"}]
        assert 0 < inference_window(events) < MODEL_ATTEMPT_SECONDS
        assert inference_window(events) + 6.5 + MODEL_ATTEMPT_SECONDS <= LOCAL_INFERENCE_SECONDS
        events.append({"elapsed_ms": 7000})
        assert inference_window(events) == 0
