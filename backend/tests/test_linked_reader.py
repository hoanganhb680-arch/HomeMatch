"""Cross-sentence rent relations must be auditable even after losing one call."""

import asyncio
import json

import httpx
import pytest
from test_batch_binding import typed
from test_source_scope import example

from app.research_contract import disposition_schema
from app.research_intelligence import ResearchModel
from app.research_linked import link_schema
from app.research_local import Loopback, local_pool


@pytest.fixture(autouse=True, params=["0", "1"], ids=["linked-v10", "decision"])
def reader_variant(request, monkeypatch):
    monkeypatch.setenv("F02_DECISION_SUPPORT", request.param)
    monkeypatch.setenv("F02_DECISION_READER", "1")
    return request.param == "1"


def audit(data, *, relation="SINGLE", exception="NONE", line=0):
    return {k: {"exception": exception, "relation": relation, "subject_line": line} for k in data}


@pytest.mark.parametrize("loss", [0, 1, 2, 3])
@pytest.mark.parametrize("reverse", [False, True])
async def test_links_survive_missing_transport_without_sharing_evidence(monkeypatch, loss, reverse):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    calls = []
    texts = [
        "Flat for private rent. Two beds. Rent 3,500,000 VND/month.",
        "Room with two beds. I still live here. One berth 3,500,000 VND/month.",
        "Private rental. Rent 3,500,000 VND/month. Already let.",
    ]
    rows = [typed(i) for i in range(len(texts))]
    for i in reversed(range(3)) if reverse else range(3):
        (row,) = await search.read_document(rows[i], texts[i])
        search.rows[row.key] = row

    async def infer(task, data, schema):
        calls.append(task)
        if len(calls) == loss:
            raise TimeoutError
        if task == "local_lease_audit":
            return audit(data), {}
        out = {}
        for k, doc in data.items():
            role = ("HOME", "SHARE", "CLOSED")[texts.index(doc)]
            if task == "local_offer_state":
                state = {"HOME": "PRIVATE", "SHARE": "SHARE", "CLOSED": "BLOCKED"}[role]
                out[k] = {"state": state, "dwelling": "Flat" if role == "HOME" else ""}
                continue
            out[k] = {
                "billing": "REGULAR",
                "kind": role,
                "dwelling": "Flat" if role == "HOME" else "",
            }
        return out, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    leads = search.snapshot()[0]["leads"]
    assert [(r.key, r.match_group) for r in leads] == [(rows[0].key, "MATCHES_LISTING")]
    assert len(calls) <= 3
    assert search.model.outcomes[rows[2].key] == "SCREEN_WITHDRAWN"


class MemoryJournal:
    def __init__(self):
        self.events = []
        self.receipts = {}

    def reserve_model(self, task, key):
        return True

    def complete_model(self, event, receipt):
        self.events.append(event)
        if receipt is not None:
            self.receipts[event["key"]] = receipt


async def test_receipts_cannot_move_to_peer_or_changed_post(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    journal = MemoryJournal()
    data = {"1": "Small private apartment.", "2": "Large studio."}
    schema = link_schema(tuple(data))

    async def infer(*_):
        return {
            "1": {"billing": "REGULAR", "dwelling": "apartment", "kind": "HOME"},
            "2": {"billing": "REGULAR", "dwelling": "studio", "kind": "HOME"},
        }, {}

    first = ResearchModel(journal, local=infer)
    task = "local_entitlement"
    reply = await first.call(task, data, schema, lambda x: x)
    assert reply and len(journal.receipts) == 1
    assert "apartment" not in json.dumps(journal.receipts)
    second = ResearchModel(journal)
    second.disabled = True
    second.receipts = journal.receipts
    assert await second.call(task, data, schema, lambda x: x) == reply
    assert not await second.call(task, dict(reversed(data.items())), schema, lambda x: x)
    assert not await second.call(
        task, {**data, "1": "Small private apartment. Rented."}, schema, lambda x: x
    )
    assert len(journal.events) == 1


@pytest.mark.parametrize("fault", ["foreign", "timeout", "veto", "missing", "rate-change"])
async def test_incomplete_or_contradictory_evidence_does_not_publish(monkeypatch, fault):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    (row,) = await search.read_document(typed(0), "Flat to lease. Asking 3,500,000 VND/month.")
    search.rows[row.key] = row

    async def infer(task, data, schema):
        if task == "local_lease_audit":
            return audit(data), {}
        if fault == "timeout":
            raise TimeoutError
        noun = {"foreign": "penthouse", "missing": ""}.get(fault, "Flat")
        if task == "local_offer_state":
            state = "SHARE" if fault == "veto" else "PRIVATE"
            return {k: {"state": state, "dwelling": noun} for k in data}, {}
        kind = "SHARE" if fault == "veto" and task == "local_counterparty" else "HOME"
        return {
            k: {
                "billing": "LIMITED" if fault == "rate-change" else "REGULAR",
                "dwelling": noun,
                "kind": kind,
            }
            for k in data
        }, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert not search.snapshot()[0]["leads"]
    assert len(search.model.events) <= 3


@pytest.mark.parametrize("available", [True, False])
async def test_cancelled_provider_must_release_slot_before_retry(monkeypatch, available):
    from app import research_local

    actions = []

    async def infer(self, task, data, schema):
        actions.append("infer")
        if len(actions) == 1:
            raise TimeoutError
        return {"ad1": {"actor": "CO_TENANT", "terms": "RESTRICTED"}}, {}

    async def probe(request):
        assert request.method == "GET" and request.url.path == "/slots"
        assert request.url.params["fail_on_no_slot"] == "1" and not request.content
        assert len(model.events) == 1
        actions.append("probe")
        if actions.count("probe") == 1:
            return httpx.Response(503)
        return httpx.Response(200 if available else 403)

    monkeypatch.setattr(Loopback, "__call__", infer)
    client = httpx.AsyncClient(transport=httpx.MockTransport(probe))
    monkeypatch.setattr(research_local, "local_client", lambda: client)
    model = ResearchModel(None, local=Loopback(1))
    args = ("local_disposition", {"ad1": "text"}, disposition_schema(("ad1",)), lambda x: x)
    async with local_pool():
        assert await model.call(*args) is None
        result = await model.call(*args, retry_transport=True)
    assert actions == ["infer", "probe", "probe"] + (["infer"] if available else [])
    assert (result is not None) == available
    assert len(model.events) == (2 if available else 1)


async def test_shared_slot_cancellation_no_attempt_or_lease_leak(monkeypatch):
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def infer(self, task, data, schema):
        calls.append(self)
        entered.set()
        await release.wait()
        return {"ad1": {"actor": "CO_TENANT", "terms": "RESTRICTED"}}, {}

    monkeypatch.setattr(Loopback, "__call__", infer)

    def run(model):
        return model.call(
            "local_disposition", {"ad1": "text"}, disposition_schema(("ad1",)), lambda x: x
        )

    journal = MemoryJournal()
    a, b, c = (ResearchModel(journal, local=Loopback(1)) for _ in range(3))
    async with local_pool():
        first = asyncio.create_task(run(a))
        await asyncio.wait_for(entered.wait(), 1)
        cancelled = asyncio.create_task(run(b))
        last = asyncio.create_task(run(c))
        await asyncio.sleep(0)
        assert len(calls) == 1 and not b.events and not c.events
        cancelled.cancel()
        with pytest.raises(asyncio.CancelledError):
            await cancelled
        release.set()
        await asyncio.wait_for(asyncio.gather(first, last), 1)
    assert len(journal.events) == 2 and not b.events
    assert "slot_wait_ms" in c.events[0]


async def test_overflow_uses_estimated_top_five_impact_and_reports_unread(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    rows = [typed(i) for i in range(16)]
    for i, row in enumerate(rows):
        (result,) = await search.read_document(
            row, f"Studio for rent 3,500,000 VND/month. Floor {i}."
        )
        search.rows[result.key] = result
    chosen = rows[-1]

    def projected(urls):
        assert chosen.url in urls
        return {url: (int(url != chosen.url), 0) for url in urls}

    search.verification_impact = projected

    async def infer(task, data, schema):
        if task == "local_lease_audit":
            return audit(data), {}
        if task == "local_offer_state":
            return {k: {"state": "PRIVATE", "dwelling": "Studio"} for k in data}, {}
        return {k: {"billing": "REGULAR", "dwelling": "Studio", "kind": "HOME"} for k in data}, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert len(search.model.events) == 3
    checked = [r for r in rows if search.model.outcomes[r.key] == "RENT_ONLY"]
    assert len(checked) > 5 and chosen in checked
    for row in rows:
        if row not in checked:
            assert search.model.outcomes[row.key] == "AUDIT_LIMIT"
            assert search.rows[row.key].unit_scope_pending
    assert len(checked) < len(rows)


async def test_no_single_unanchored_cross_sentence_claim_can_pass(monkeypatch, reader_variant):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    search = example()
    (row,) = await search.read_document(typed(0), "Studio advertised. Payment 3,500,000 VND/month.")
    search.rows[row.key] = row

    async def infer(task, data, schema):
        if task == "local_lease_audit":
            return audit(data), {}
        if task == "local_offer_state":
            return {k: {"state": "PRIVATE", "dwelling": "Studio"} for k in data}, {}
        if task == ("local_entitlement" if reader_variant else "local_counterparty"):
            raise TimeoutError
        return {k: {"billing": "REGULAR", "dwelling": "Studio", "kind": "HOME"} for k in data}, {}

    search.model.local = infer
    await search.verify_pending(opportunistic=False)
    assert not search.snapshot()[0]["leads"]
    assert search.model.outcomes[row.key] == "NEEDS_CORROBORATION"
