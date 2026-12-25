"""Contract tests for bounded re-reading. No answer is a positive by default."""

import httpx
import pytest
from test_batch_binding import typed
from test_evidence_engine import lead
from test_source_scope import example


async def run_batch(monkeypatch, infer, *, structured=True, spent=0):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    search = example()
    search.model.local = infer
    search.model.events = [{"key": str(i)} for i in range(spent)]
    rows = []
    for i in range(4):
        ad = (
            typed(i)
            if structured
            else lead(url=f"https://trohanoi.com/ha-noi/area/suite.{i}", floor_area_m2=25)
        )
        body = f"Apartment on street {i}." if structured else f"Flat {i}, 3.5 million monthly."
        (row,) = await search.read_document(ad, body)
        rows.append(row)
        search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    assert len(search.model.events) <= 3
    report = search.snapshot()[0]
    assert not report["summary"]["matched"]
    for item in report["leads"]:
        assert item.availability == "UNCONFIRMED"
        assert any(
            f.field == "budget.max" and f.status == "UNKNOWN" for f in item.criteria_findings
        )
    shown = {x.key for x in report["leads"]}
    return {i for i, r in enumerate(rows) if r.key in shown}


@pytest.mark.parametrize("structured", [True, False])
@pytest.mark.parametrize("failure", ["timeout", "abstain"])
async def test_two_remaining_reads_can_recover_scope_without_granting_hard(
    monkeypatch, structured, failure
):
    async def infer(task, data, schema):
        if task in {"local_tenure", "local_screen"}:
            if failure == "timeout":
                raise httpx.ReadTimeout("no response")
            unknown = "OTHER" if structured else {"kind": "UNCERTAIN", "quote": ""}
            return dict.fromkeys(data, unknown), {}
        if task in {"local_catalog", "local_price_review"}:
            positive = "NONE" if structured else "FIXED"
            opposite = "AMOUNT" if structured else "NONE"
            return dict(zip(data, [positive, positive, opposite, positive], strict=True)), {}
        assert task == "local_recovery"
        assert all("Private flat" not in body for body in data.values())
        votes = [
            {"offer": "UNIT", "status": "UNSTATED"},
            {"offer": "SHARE", "status": "CURRENT"},
            {"offer": "UNIT", "status": "WITHDRAWN"},
        ]
        expected = {"ad1": votes[0], "ad2": votes[1], "ad4": votes[2]}
        if not structured:
            expected["ad3"] = votes[0]
        assert set(data) == set(expected)
        return expected, {}

    assert await run_batch(monkeypatch, infer, structured=structured) == {0}


@pytest.mark.parametrize("fault", ["none", "invalid", "timeout", "expired", "partial"])
async def test_abstention_preserves_vetoes_and_requires_both_reviews(monkeypatch, fault):
    async def infer(task, data, schema):
        if task == "local_tenure":
            return dict(zip(data, ["OTHER", "SHARED", "UNAVAILABLE", "TERMS"], strict=True)), {}
        if task == "local_catalog":
            assert len(data) == 1
            if fault == "invalid":
                return {"unknown_key": "NONE"}, {}
            if fault == "timeout":
                raise TimeoutError
            return dict.fromkeys(data, "NONE"), {}
        assert task == "local_recovery"
        if fault == "partial":
            raise TimeoutError
        return {key: {"offer": "UNIT", "status": "UNSTATED"} for key in data}, {}

    result = await run_batch(monkeypatch, infer, spent=int(fault == "expired"))
    assert result == ({0} if fault == "none" else set())


async def test_resume_after_a_lost_first_call_replays_closed_votes_only(monkeypatch):
    from app.research_intelligence import ResearchModel

    monkeypatch.setenv("F02_READER_POLICY", "compact")
    events = []
    receipts = {}

    class Ledger:
        def reserve_model(self, task, key):
            assert len(events) < 3
            assert key not in receipts
            return True

        def complete_model(self, event, receipt):
            events.append(event)
            if receipt:
                receipts[event["key"]] = receipt

    async def read(task, data, schema):
        if task == "local_tenure":
            raise httpx.ReadTimeout("no response")
        if task == "local_catalog":
            return dict.fromkeys(data, "NONE"), {}
        assert task == "local_recovery"
        return {
            k: {"offer": "UNIT", "status": "WITHDRAWN" if "upper" in v else "UNSTATED"}
            for k, v in data.items()
        }, {}

    async def replay(lower):
        search = example()
        search.model = ResearchModel(Ledger(), local=read)
        search.model.events = list(events)
        search.model.receipts = dict(receipts)
        for i, body in enumerate([lower, "Apartment on the upper floor"]):
            (row,) = await search.read_document(typed(i), body)
            search.rows[row.key] = row
        await search.verify_pending(opportunistic=False)
        return [r.key for r in search.snapshot()[0]["leads"]]

    for _ in range(2):
        assert await replay("Apartment on the lower floor") == [typed(0).key]
        assert len(events) == 3
        assert events[0]["failure"] == "ReadTimeout"
        assert len(receipts) == 2
        assert "floor" not in str(receipts)
    # Changing one document makes the old packet inapplicable. No budget reset.
    assert await replay("Apartment no longer available") == []
    assert len(events) == 3
