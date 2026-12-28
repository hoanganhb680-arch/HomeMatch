import pytest
from test_evidence_engine import lead
from test_normalized_research import normalize

from app.research_queue import EvidenceQueue


def test_no_new_reader_call_when_past_timings_exceed_remaining_deadline(monkeypatch):
    import time
    from contextlib import nullcontext
    from types import SimpleNamespace

    from app.research_runtime import JobResearchHooks

    job = SimpleNamespace(
        execution={},
        deadline=time.time() + 15,
        report={
            "read_until": time.time() + 1,
            "model_actions": [
                {"key": "a", "task": "local_screen", "elapsed_ms": 2900, "status": "OK"}
            ],
        },
    )
    hooks = JobResearchHooks(None, None, None, None)
    monkeypatch.setattr(hooks, "locked", lambda: nullcontext(job))
    assert not hooks.reserve_model("local_screen", "b")
    assert len(job.report["model_actions"]) == 1
    job.report["read_until"] = time.time() + 10
    assert hooks.reserve_model("local_screen", "b")
    assert not hooks.reserve_model("local_screen", "b")
    assert job.execution["spent"]["model"] == 2


async def test_reader_budget_stops_at_parent_and_records_failed_screen(monkeypatch):
    import asyncio
    import time
    from contextlib import nullcontext
    from types import SimpleNamespace

    from app.research_intelligence import ResearchModel
    from app.research_queue import scope_schema
    from app.research_runtime import JobResearchHooks

    async def slow(*args):
        await asyncio.sleep(1)
        raise AssertionError("the parent window elapsed before this response")

    job = SimpleNamespace(
        execution={}, deadline=time.time() + 1, report={"read_until": time.time() + 0.15}
    )
    hooks = JobResearchHooks(None, None, None, None)
    monkeypatch.setattr(hooks, "locked", lambda: nullcontext(job))
    reader = ResearchModel(hooks, local=slow)
    assert await reader.call("local_screen", {"1": "test"}, scope_schema(("1",)), str) is None
    (event,) = job.report["model_actions"]
    assert event["status"] == "UNAVAILABLE"
    assert 0 < event["remaining_ms"] <= 150 and event["documents"] == 1
    assert event["failure"] == "TimeoutError"


async def test_late_provider_response_is_charged_but_never_replayed(monkeypatch):
    import asyncio
    import time
    from contextlib import nullcontext
    from types import SimpleNamespace

    from app.research_intelligence import ResearchModel
    from app.research_queue import scope_schema
    from app.research_runtime import JOURNAL_RESERVE_SECONDS, JobResearchHooks

    async def ignores_cancellation(*args):
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            return {"1": {"kind": "UNIT", "quote": "Apartment"}}, {}

    job = SimpleNamespace(
        execution={},
        deadline=time.time() + 10,
        report={"read_until": time.time() + JOURNAL_RESERVE_SECONDS + 0.1},
    )
    hooks = JobResearchHooks(None, None, None, None)
    monkeypatch.setattr(hooks, "locked", lambda: nullcontext(job))
    reader = ResearchModel(hooks, local=ignores_cancellation)
    result = await reader.call(
        "local_screen", {"1": "Apartment"}, scope_schema(("1",)), lambda x: x
    )
    assert result is None
    events, receipts = hooks.previous_model_work()
    assert not receipts
    assert len(events) == 1 and events[0]["failure"] == "TimeoutError"


def test_proposal_has_both_eligibility_and_fee_exception():
    from app.research_offer_reader import Inventory, select_offer

    offer = {
        "unit": "flat",
        "state": "OPEN",
        "rent_quote": "3.5 monthly",
        "period": "monthly",
        "monthly_vnd": 3500000,
        "exception": "occupants must be students",
        "exception_kind": "ELIGIBILITY",
    }
    book = Inventory.model_validate(
        {
            "offers": [offer],
            "charges": "UNKNOWN",
            "coverage": "",
            "per_unit": None,
            "per_person": None,
        }
    )
    assert (
        select_offer(book, lead(), "flat 3.5 monthly, occupants must be students")[1]
        == "RESTRICTION"
    )


def test_overlong_citation_abstains_only_for_its_own_item():
    from app.research_queue import restore_screen

    restored = restore_screen(
        {"1": {"1": "dwelling " * 40}, "2": {"1": "vacant bed"}},
        {
            "1": {"availability": "UNSTATED", "kind": "UNIT", "line": 1},
            "2": {"availability": "UNSTATED", "kind": "SHARE", "line": 1},
        },
    )
    assert restored["1"]["kind"] == "UNCERTAIN"
    assert restored["2"]["kind"] == "SHARE"


@pytest.mark.parametrize(
    "body,match",
    [
        ("3 500 000 VND/month", True),
        ("3.500.000 VND/month", True),
        ("3,500,000 VND/month per occupant", False),
        ("3,500,000 VND/day", False),
        ("was 3,500,000 VND/month", False),
        ("3500000 VND/month, now 6100000 VND/month", False),
    ],
)
def test_price_echo_must_reproduce_the_entire_source_field(body, match):
    from app.research_queue import echoes_price

    assert echoes_price(lead(price_quote="3500000 VND/month", rent_vnd=3500000), body) == match


def test_numbered_screen_references_are_local_to_each_document():
    from app.research_binding import indexed_packet
    from app.research_queue import restore_screen

    docs = indexed_packet({"a": "Flat. Rent here.", "b": "A different dwelling."})
    result = restore_screen(
        docs,
        {
            "a": {"availability": "UNSTATED", "kind": "UNIT", "line": 2},
            "b": {"availability": "UNSTATED", "kind": "UNIT", "line": 2},
        },
    )
    assert result["a"] == {"kind": "UNIT", "quote": "Rent here."}
    assert result["b"]["kind"] == "UNCERTAIN"


def test_reassessment_can_recover_an_authorized_observation_outside_top():
    from time import time
    from types import SimpleNamespace

    from app.research_reassessment import eligible_report, evidence_version, reusable

    row = lead().model_dump(mode="json")
    job = SimpleNamespace(
        status="COMPLETED",
        expires_at=time() + 60,
        report={
            "schema_version": 2,
            "evidence_policy": evidence_version(),
            "leads": [],
            "uncertain": [row],
        },
    )
    assert eligible_report(job, time())
    assert len(reusable(job, time(), 60)) == 1
    job.report["uncertain"] = [dict(row, source="private")]
    assert not eligible_report(job, time())


async def test_unqualified_place_with_multiple_provinces_not_ranked_as_one(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    from test_source_scope import example

    s = example()
    s.area = "Tây Hồ"
    s.possible_regions = {"Hà Nội", "Thanh Hóa"}
    s.document["items"]["location.area"] = {"value": s.area, "strength": "HARD", "state": "KNOWN"}
    r = lead(
        published_region="Hà Nội",
        published_district="Tây Hồ",
        floor_area_m2=30,
        evidence="MONTHLY_MENTION",
    )
    s.rows[r.key] = r
    assert not s.snapshot()[0]["leads"]
    assert s.snapshot()[0]["uncertain"][0].review_reason == "AMBIGUOUS_REGION"


async def test_timing_fields_never_persist_untrusted_strings():
    from app.research_intelligence import ResearchModel
    from app.research_queue import scope_schema

    async def local(*args):
        return {"1": {"kind": "UNIT", "quote": "unit"}}, {
            "totalTokenCount": 42,
            "timings": {"prompt_ms": 15, "predicted_ms": 40, "private": "secret"},
        }

    m = ResearchModel(None, local=local)
    await m.call("local_screen", {"1": "unit"}, scope_schema(("1",)), lambda x: x)
    assert m.events[0]["prompt_ms"] == 15 and m.events[0]["predicted_ms"] == 40
    assert "secret" not in str(m.events)


def test_canonical_words_require_full_number_and_duration():
    assert normalize("Flat ba triệu năm trăm nghìn monthly").evidence == "MONTHLY_MENTION"
    for text in (
        "Flat hai mươi ba triệu năm trăm nghìn monthly",
        "Flat ba triệu năm trăm nghìn một trăm monthly",
        "Flat ba triệu năm trăm nghìn",
    ):
        assert normalize(text).evidence != "MONTHLY_MENTION"


def test_price_with_room_number_and_separate_contact():
    queue = EvidenceQueue()
    assert queue.offer(lead(), "Unit 23 — 3.500.000 VND monthly", None)
    assert not queue.offer(lead(), "Unit 23 — 3.500.000 VND monthly. 0987/654/321", None)
    assert not queue.offer(lead(), "Unit 23 — 3.500.000 VND monthly. 09 87 65 43 21", None)


@pytest.mark.parametrize("price", ["3,5", "3.500.000"])
async def test_changed_price_stays_out_even_with_positive_screen(price):
    from test_source_scope import example

    s = example()

    async def classify(task, data, schema):
        if task == "local_screen":
            return {k: {"kind": "UNIT", "quote": "Studio"} for k in data}, {}
        return {
            "offers": [],
            "coverage": "",
            "charges": "UNKNOWN",
            "per_unit": None,
            "per_person": None,
        }, {}

    s.model.local = classify
    for i in range(2):
        row = lead(floor_area_m2=28, url=f"https://trohanoi.com/ha-noi/area/change.{i}")
        units = "VND" if price.endswith("000") else "million"
        current = "6.000.000" if price.endswith("000") else "6"
        (r,) = await s.read_document(
            row, f"Studio {current} {units} monthly. Previously {price} {units} monthly."
        )
        s.rows[row.key] = r
    await s.verify_pending(opportunistic=False)
    assert not s.snapshot()[0]["leads"]
