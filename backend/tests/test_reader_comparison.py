"""Different publications, perspectives and model revisions cannot share a proof."""

import json

import pytest
from test_batch_binding import typed
from test_linked_reader import MemoryJournal
from test_source_scope import example

from app.research_intelligence import ResearchModel
from app.research_linked import audit_schema, link_schema
from app.research_runtime import decision_reader, evidence_version


@pytest.mark.parametrize("loss", [0, 1, 2])
@pytest.mark.parametrize("reverse", [False, True])
async def test_linked_pair_only_reports_verified_publications(monkeypatch, loss, reverse):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    s = example()
    ads = [
        "Private apartment for rent. 3,500,000 VND/month. The apartment has two beds.",
        "Room 3,500,000 VND/month, first month waived.",
        "Studio 3,500,000 VND/month. Update: already taken.",
        "Suite 3,500,000 VND/month. Each of us pays this much.",
    ]
    for i in reversed(range(len(ads))) if reverse else range(len(ads)):
        (r,) = await s.read_document(typed(i), ads[i])
        s.rows[r.key] = r
    calls = []

    async def local(task, data, schema):
        calls.append(task)
        if len(calls) == loss:
            raise TimeoutError
        if task == "local_lease_audit":
            votes = {}
            for k, body in data.items():
                i = next(
                    i for i, text in enumerate(ads) if text.split()[0] in body.split("Title:")[0]
                )
                votes[k] = {
                    "relation": ("SINGLE", "SINGLE", "CLOSED", "SINGLE")[i],
                    "subject_line": 1,
                    "exception": "RENT" if i == 1 else "NONE",
                }
            return votes, {}
        assert ads[0] in data.values()
        assert set(data.values()) <= {ads[0], ads[3]}
        if task == "local_offer_state":
            return {
                k: {"state": "SHARE" if v == ads[3] else "PRIVATE", "dwelling": "apartment"}
                for k, v in data.items()
            }, {}
        assert task in {"local_entitlement", "local_counterparty"}
        return {
            k: {
                "kind": "SHARE" if v == ads[3] else "HOME",
                "dwelling": "apartment",
                "billing": "REGULAR",
            }
            for k, v in data.items()
        }, {}

    s.model.local = local
    await s.verify_pending(opportunistic=False)
    assert [r.key for r in s.snapshot()[0]["leads"]] == [typed(0).key]
    assert len(calls) == 3


@pytest.mark.parametrize("failure", ["invalid_ref", "no_rates", "quote", "billing", "outage"])
async def test_incomplete_proofs_are_never_published(monkeypatch, failure):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    s = example()
    (r,) = await s.read_document(
        typed(0), "Flat 3,500,000 VND/month. Maintenance 70,000 VND/person."
    )
    s.rows[r.key] = r
    events = []

    async def infer(task, data, schema):
        events.append(task)
        if task == "local_rate_audit":
            return {
                k: {
                    "subject_line": 9 if failure == "invalid_ref" else 1,
                    "relation": "SINGLE",
                    "exception": "NONE",
                    "charges": "UNKNOWN" if failure == "no_rates" else "SERVICES",
                }
                for k in data
            }, {}
        if failure == "outage":
            raise TimeoutError
        if task == "local_offer_state":
            return {
                k: {"state": "PRIVATE", "dwelling": "villa" if failure == "quote" else "Flat"}
                for k in data
            }, {}
        return {
            k: {
                "kind": "HOME",
                "billing": "LIMITED" if failure == "billing" else "REGULAR",
                "dwelling": "villa" if failure == "quote" else "Flat",
            }
            for k in data
        }, {}

    s.model.local = infer
    await s.verify_pending(opportunistic=False)
    assert not s.snapshot()[0]["leads"]
    expected = {"invalid_ref": 1, "no_rates": 1, "outage": 3, "quote": 3}
    # The status reader checks availability separately from billing.
    assert len(events) == expected.get(failure, 3 if decision_reader() else 2)


async def test_reader_receipts_are_bound_to_model_and_slots(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "linked")
    monkeypatch.setenv("F02_READER_SHA256", "ab" * 32)
    rev = evidence_version()
    journal = MemoryJournal()
    data = {"1": "apartment", "2": "cottage"}

    async def infer(task, data, schema):
        if task == "local_lease_audit":
            return {
                k: {"subject_line": 1, "exception": "NONE", "relation": "SINGLE"} for k in data
            }, {}
        return {
            k: {"kind": "HOME", "billing": "REGULAR", "dwelling": v} for k, v in data.items()
        }, {}

    for task, schema in [
        ("local_lease_audit", audit_schema(tuple(data), "local_lease_audit")),
        ("local_entitlement", link_schema(tuple(data))),
    ]:
        model = ResearchModel(journal, local=infer)
        reply = await model.call(task, data, schema, lambda x: x)
        assert reply
        restored = ResearchModel(journal)
        restored.disabled = True
        restored.receipts = journal.receipts
        assert await restored.call(task, data, schema, lambda x: x) == reply
        assert not await restored.call(task, dict(reversed(data.items())), schema, lambda x: x)
        with monkeypatch.context() as m:
            m.setenv("F02_READER_SHA256", "bc" * 32)
            assert evidence_version() != rev
            assert not await restored.call(task, data, schema, lambda x: x)
    assert len(journal.events) == len(journal.receipts) == 2
    assert all(text not in json.dumps(journal.receipts) for text in data.values())
    monkeypatch.setenv("F02_READER_SHA256", "not-a-hash")
    with pytest.raises(ValueError):
        evidence_version()


def test_local_payload_does_not_build_other_grammars(monkeypatch):
    from app import research_queue
    from app.research_local import REVIEW_TOKEN_LIMIT, local_payload

    def unexpected(*args):
        raise AssertionError("built an unrelated grammar")

    monkeypatch.setattr(research_queue, "conversion_packet", unexpected)
    data = {"2": "Cottage. Updated today.", "1": "Apartment."}
    render = local_payload("local_entitlement", data, link_schema(tuple(data)))
    assert render["max_tokens"] == REVIEW_TOKEN_LIMIT
    assert list(json.loads(render["messages"][1]["content"])) == list(data)
    assert "Cottage" not in render["messages"][0]["content"]
    shapes = render["response_format"]["json_schema"]["schema"]["$defs"]
    assert "Cottage" in shapes["Lease_2"]["properties"]["dwelling"]["enum"]
    assert "Cottage" not in shapes["Lease_1"]["properties"]["dwelling"]["enum"]
    with pytest.raises(ValueError):
        local_payload("local_entitlement", data, link_schema(tuple(reversed(data))))
    with pytest.raises(ValueError):
        local_payload("local_lease_audit", data, link_schema(tuple(data)))
    with pytest.raises(ValueError):
        local_payload("unsupported", data, link_schema(tuple(data)))


def test_lease_schema_default_and_explicit_calls_use_the_same_wire_contract():
    from app.research_local import local_payload

    data = {"1": "A furnished apartment, rent unchanged."}
    task = "local_lease_audit"
    implicit = audit_schema(tuple(data))
    explicit = audit_schema(tuple(data), task=task)
    assert local_payload(task, data, implicit) == local_payload(task, data, explicit)
    with pytest.raises(ValueError):
        local_payload("local_rate_audit", data, implicit)
