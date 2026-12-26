"""An interruption must not turn an ad for a bed into a private lease."""

import pytest
from test_batch_binding import typed
from test_source_scope import example

TEXTS = [
    "Studio 3,500,000 VND/month, two beds included.",
    "I am staying. Your share is 3,500,000 VND/month.",
    "Apartment 3,500,000 VND/month, the entire place.",
]


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("lost", [0, 1, 2, 3])
async def test_cross_checked_terms_survive_one_lost_call(monkeypatch, lost, reverse):
    monkeypatch.setenv("F02_READER_POLICY", "corroborated")
    search = example()
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        if len(calls) == lost:
            raise TimeoutError
        if task == "local_disposition":
            return {k: {"actor": "PROVIDER", "terms": "MONTHLY"} for k in data}, {}
        assert task in {"local_contract", "local_contract_check"}
        return {
            k: {
                "state": "OFFER",
                "basis": "SHARE" if "I am staying" in text else "PRIVATE",
                "dwelling": "Studio" if "Studio" in text else "Apartment",
            }
            for k, text in data.items()
        }, {}

    search.model.local = infer
    for i in reversed(range(len(TEXTS))) if reverse else range(len(TEXTS)):
        (row,) = await search.read_document(typed(i), TEXTS[i])
        search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    result = search.snapshot()[0]["leads"]
    assert {r.key for r in result} == {typed(0).key, typed(2).key}
    assert all(
        r.match_group == "MATCHES_LISTING" and r.availability == "UNCONFIRMED" for r in result
    )
    assert len(calls) == len(search.model.events) == 3


@pytest.mark.parametrize(
    ("state", "basis"),
    [
        ("TAKEN", "PRIVATE"),
        ("SEEKING", "PRIVATE"),
        ("UNKNOWN", "PRIVATE"),
        ("OFFER", "SHARE"),
        ("OFFER", "OTHER"),
    ],
)
def test_no_majority_can_override_contrary_evidence(state, basis):
    from app.research_contract import Lease, corroborate
    from app.research_queue import Document, review_candidates

    entry = review_candidates([Document(typed(0), TEXTS[0], None)])["1"]
    first = Lease(state="OFFER", basis="PRIVATE", dwelling="Studio")
    other = Lease(state=state, basis=basis, dwelling="Studio")
    for readings in ([first, other], [other, first], [other], []):
        assert corroborate(entry, "FIXED", readings)[0] is None
    assert corroborate(entry, "UNKNOWN", [first, first])[0] is None


@pytest.mark.parametrize(
    ("body", "noun", "status"),
    [
        ("Studio. Your share is 3,500,000 VND/month.", "Studio", "MISSING_UNIT"),
        ("Studio 3,500,000 VND/month.", "Apartments", "MISSING_UNIT"),
        ("Studio 3,500,000 VND/month.", "Stud", "MISSING_UNIT"),
        ("Studio 3,500,000 VND/week.", "Studio", "PRICE_UNBOUND"),
        ("Studio 3,500,000 VND.", "Studio", "UNBOUND_PERIOD"),
        ("Studio 3,500,000 VND/month.", "Studio", "RENT_ONLY"),
    ],
)
def test_binding_survives_two_wrong_semantic_votes(body, noun, status):
    from app.research_contract import Lease, corroborate
    from app.research_queue import Document, review_candidates

    entry = review_candidates([Document(typed(0), body, None)])["1"]
    decision = Lease(state="OFFER", basis="PRIVATE", dwelling=noun)
    result, reason = corroborate(entry, "FIXED", [decision, decision])
    assert reason == status
    if reason == "RENT_ONLY":
        assert result.reader_review and result.availability == "UNCONFIRMED"
        assert result.detail_price_quote in body
    elif reason == "UNBOUND_PERIOD":
        assert not result.reader_review and not result.detail_price_quote
    else:
        assert result is None


@pytest.mark.parametrize(
    "mode", ["double_timeout", "peer_quote", "empty", "tenant", "closed", "partial"]
)
async def test_no_confirmation_from_one_vote_or_unbound_citation(monkeypatch, mode):
    monkeypatch.setenv("F02_READER_POLICY", "corroborated")
    search = example()

    async def infer(task, data, schema):
        if task == "local_disposition":
            actor = "TENANT" if mode == "tenant" else "PROVIDER"
            return {
                k: {"actor": actor, "terms": "CLOSED" if mode == "closed" else "MONTHLY"}
                for k in data
            }, {}
        if mode == "double_timeout":
            raise TimeoutError
        noun = {"peer_quote": "Townhouse", "empty": "", "partial": "Stud"}.get(mode, "Studio")
        return {k: {"state": "OFFER", "basis": "PRIVATE", "dwelling": noun} for k in data}, {}

    search.model.local = infer
    (row,) = await search.read_document(typed(0), TEXTS[0] + " Studio for rent.")
    search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    assert not search.snapshot()[0]["leads"]
    assert len(search.model.events) <= 3


async def test_resume_after_timeout_validates_receipt_against_original_document(monkeypatch):
    from app.research_intelligence import ResearchModel

    monkeypatch.setenv("F02_READER_POLICY", "corroborated")
    events, receipts = [], {}

    class Journal:
        def reserve_model(self, task, key):
            assert len(events) < 3
            events.append({"task": task, "key": key, "status": "STARTED"})
            return True

        def complete_model(self, event, receipt):
            events[-1] = event
            if receipt:
                receipts[event["key"]] = receipt

    async def infer(task, data, schema):
        if task == "local_disposition":
            return {k: {"actor": "PROVIDER", "terms": "MONTHLY"} for k in data}, {}
        if task == "local_contract":
            raise TimeoutError
        return {k: {"state": "OFFER", "basis": "PRIVATE", "dwelling": "Studio"} for k in data}, {}

    card = typed(0)

    async def execute(body):
        search = example()
        search.model = ResearchModel(Journal(), local=infer)
        search.model.events = list(events)
        search.model.receipts = dict(receipts)
        (row,) = await search.read_document(card, body)
        search.rows[row.key] = row
        await search.verify_pending(opportunistic=False)
        return search.snapshot()[0]["leads"]

    (lead,) = await execute(TEXTS[0])
    assert lead.match_group == "MATCHES_LISTING"
    assert len(receipts) == 2 and "Studio" not in str(receipts)
    events[1]["status"] = "STARTED"
    assert await execute(TEXTS[0]) == [lead]
    assert not await execute(TEXTS[0] + " Lease cancelled.")
    assert len(events) == 3


@pytest.mark.parametrize("late", [1, 2, 3])
async def test_real_cancellation_never_uses_late_answer(monkeypatch, late):
    import asyncio
    import time

    from app.research_intelligence import ResearchModel
    from app.research_runtime import ModelWindow

    monkeypatch.setenv("F02_READER_POLICY", "corroborated")
    deadline = time.time() + 1
    events = []
    cancelled = []

    class Journal:
        def reserve_model(self, task, key):
            assert len(events) < 3
            return ModelWindow(
                min(deadline, time.time() + 0.02) if len(events) + 1 == late else deadline
            )

        def complete_model(self, event, receipt):
            events.append(event)
            if len(events) == late:
                assert receipt is None and event["status"] == "UNAVAILABLE"

    async def infer(task, data, schema):
        is_late = len(events) + 1 == late
        if is_late:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.append(task)
        if task == "local_disposition":
            return {
                k: {"actor": "CO_TENANT" if is_late else "PROVIDER", "terms": "MONTHLY"}
                for k in data
            }, {}
        return {
            k: {"state": "TAKEN" if is_late else "OFFER", "basis": "PRIVATE", "dwelling": "Studio"}
            for k in data
        }, {}

    search = example()
    search.model = ResearchModel(Journal(), local=infer)
    (row,) = await search.read_document(typed(0), TEXTS[0])
    search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    (lead,) = search.snapshot()[0]["leads"]
    assert lead.match_group == "MATCHES_LISTING"
    assert len(events) == 3 and cancelled == [events[late - 1]["task"]]
    assert all(e["documents"] == 1 for e in events)
    assert events[-1]["remaining_ms"] <= 1000


@pytest.mark.parametrize(
    ("headline", "body", "noun", "expected"),
    [
        (
            "Studio with balcony",
            "Studio with two beds. Rent 3,500,000 VND/month.",
            "Studio",
            "UNBOUND_SUBJECT",
        ),
        (
            "Whole house",
            "Occupants split a house. Your part is 3,500,000 VND/month.",
            "part",
            "INSUFFICIENT_BINDING",
        ),
        (
            "Private flat",
            "A place in our apartment for 3,500,000 VND/month.",
            "apartment",
            "INSUFFICIENT_BINDING",
        ),
        (
            "Furnished apartment",
            "The apartment costs 3,500,000 VND/month.",
            "apartment",
            "RENT_ONLY",
        ),
        (
            "Furnished apartment",
            "The apartment costs 3,500,000 VND.",
            "apartment",
            "INSUFFICIENT_BINDING",
        ),
    ],
)
def test_one_remaining_audit_needs_a_grounded_price_link(headline, body, noun, expected):
    from app.research_contract import Lease, corroborate
    from app.research_queue import Document, review_candidates

    row = typed(1).model_copy(update={"title": headline})
    entry = review_candidates([Document(row, body, None)])["1"]
    result, reason = corroborate(
        entry, "FIXED", [Lease(dwelling=noun, basis="PRIVATE", state="OFFER")]
    )
    assert reason == expected
    if reason == "UNBOUND_SUBJECT":
        assert not result.reader_review and not result.detail_price_quote
    elif expected == "INSUFFICIENT_BINDING":
        assert result is None
    else:
        assert result.reader_review


def test_receipt_does_not_import_a_word_from_another_ad():
    from app.research_contract import lease_schema, literal_schema
    from app.research_offer_reader import decode_receipt, encode_receipt

    batch = {"1": "Studio for two", "2": "Loft to lease"}
    shape = literal_schema(batch).model_json_schema()
    first = shape["properties"]["1"]["$ref"].split("/")[-1]
    nouns = shape["$defs"][first]["properties"]["dwelling"]["enum"]
    assert "" in nouns and "Studio" in nouns and "Loft" not in nouns
    selection = {
        i: {"state": "OFFER", "basis": "PRIVATE", "dwelling": v.split()[0]}
        for i, v in batch.items()
    }
    schema = lease_schema(tuple(batch))
    receipt = encode_receipt(schema.model_validate(selection), batch)
    assert decode_receipt(receipt, batch) == selection
    receipt["1"]["dwelling"] = receipt["2"]["dwelling"]
    with pytest.raises(ValueError):
        decode_receipt(receipt, batch)


def test_rollback_never_reuses_other_reader_evidence(monkeypatch):
    import time
    from types import SimpleNamespace

    from test_evidence_engine import lead

    from app.research_intelligence import ResearchModel
    from app.research_reassessment import eligible_report
    from app.research_runtime import evidence_version

    monkeypatch.setenv("F02_READER_POLICY", "standard")
    job = SimpleNamespace(
        status="COMPLETED",
        expires_at=time.time() + 100,
        report={
            "schema_version": 2,
            "evidence_policy": evidence_version(),
            "leads": [lead().model_dump(mode="json")],
        },
    )
    key = ResearchModel.request_key("local_disposition", {"ad1": TEXTS[0]})
    assert eligible_report(job, time.time())
    monkeypatch.setenv("F02_READER_POLICY", "corroborated")
    assert key != ResearchModel.request_key("local_disposition", {"ad1": TEXTS[0]})
    assert not eligible_report(job, time.time())
    job.report["evidence_policy"] = evidence_version()
    assert eligible_report(job, time.time())
    monkeypatch.setenv("F02_READER_POLICY", "standard")
    assert not eligible_report(job, time.time())


def test_reader_default_and_receipt_identity(monkeypatch):
    from app.research_intelligence import ResearchModel
    from app.research_runtime import ReaderPolicy, configured_reader, evidence_version

    monkeypatch.delenv("F02_READER_POLICY", raising=False)
    monkeypatch.delenv("F02_READER_SHA256", raising=False)
    assert configured_reader() is ReaderPolicy.LINKED
    monkeypatch.delenv("F02_DECISION_SUPPORT", raising=False)
    current = evidence_version()
    assert isinstance(current, str) and current != 10
    monkeypatch.setenv("F02_DECISION_SUPPORT", "0")
    assert evidence_version() == 10
    request = {"1": TEXTS[0]}
    key = ResearchModel.request_key("local_contract", request)
    monkeypatch.setenv("F02_READER_POLICY", "corroborated")
    assert ResearchModel.request_key("local_contract", request) != key
    assert evidence_version() == 7
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    assert ResearchModel.request_key("local_contract", request) == key
    monkeypatch.setenv("F02_READER_POLICY", "typo")
    with pytest.raises(ValueError):
        configured_reader()


@pytest.mark.parametrize("shared", [True, False])
@pytest.mark.parametrize("policy", ["corroborated", "linked"])
async def test_explicit_shared_request_keeps_a_bed_provisional(monkeypatch, shared, policy):
    from test_evidence_engine import lead

    monkeypatch.setenv("F02_READER_POLICY", policy)
    search = example()
    if shared:
        search.document["items"]["property_type"] = {
            "state": "KNOWN",
            "strength": "HARD",
            "value": ["ROOM", "SHARED_ROOM"],
        }
    calls = []

    async def infer(task, data, schema):
        calls.append(task)
        if task == "local_screen":
            return {k: {"quote": "Single bunk", "kind": "SHARE"} for k in data}, {}
        if policy == "linked":
            assert task == "local_lease_audit"
            return {
                k: {"relation": "SHARE", "subject_line": 1, "exception": "NONE"} for k in data
            }, {}
        assert task == "local_disposition"
        return {k: {"actor": "CO_TENANT", "terms": "MONTHLY"} for k in data}, {}

    search.model.local = infer
    for i in range(2):
        card = lead(url=f"https://trohanoi.com/ha-noi/area/slot.{i}", floor_area_m2=25)
        (row,) = await search.read_document(
            card, "Single bunk 3,500,000 VND/month in a shared room."
        )
        search.rows[row.key] = row
    await search.verify_pending(opportunistic=False)
    leads = search.snapshot()[0]["leads"]
    private_task = "local_lease_audit" if policy == "linked" else "local_disposition"
    assert calls == (["local_screen"] if shared else [private_task])
    assert bool(leads) == shared
    for row in leads:
        assert row.match_group == "NEEDS_VERIFICATION"
        assert row.published_property_type == "SHARED_ROOM"
        assert all(f.status != "PASS" for f in row.criteria_findings if f.field == "budget.max")
