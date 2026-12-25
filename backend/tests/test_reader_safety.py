"""Black-box publication safety. Profile, source evidence and gold are independent."""

import httpx
import pytest
from test_evidence_engine import lead
from test_source_scope import example

from app.research_offer_reader import Inventory, select_offer


def scenario(request, *, budget=True):
    s = example()
    if request:
        s.document["items"]["property_type"] = {
            "state": "KNOWN",
            "strength": "HARD",
            "value": request,
        }
    if not budget:
        s.document["items"].pop("budget.max")
        s.ceiling = None
    return s


@pytest.mark.parametrize(
    "request_types,allowed", [(["ROOM"], False), (["ROOM", "SHARED_ROOM"], True), (None, False)]
)
async def test_housing_scope_changes_with_actual_request(request_types, allowed):
    s = scenario(request_types, budget=False)
    rows = []
    for i in range(2):
        row = lead(url=f"https://trohanoi.com/ha-noi/area/slot.{i}", floor_area_m2=25)
        rows.append(row)
        (r,) = await s.read_document(row, "One bunk for rent at 3.5 million monthly.")
        s.rows[r.key] = r
    assert not s.snapshot()[0]["leads"]

    async def infer(task, data, schema):
        assert task == "local_screen"
        return {k: {"kind": "SHARE", "quote": "One bunk"} for k in data}, {}

    s.model.local = infer
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    assert bool(report["leads"]) is allowed
    assert all(r.published_property_type == "SHARED_ROOM" for r in report["leads"])
    if request_types is None:
        assert any(r.review_reason == "SHARE" for r in report["uncertain"])


@pytest.mark.parametrize("budget", [True, False])
async def test_unread_scope_does_not_become_visible_after_timeout(budget):
    s = scenario(["ROOM"], budget=budget)
    row = lead(floor_area_m2=25)
    (r,) = await s.read_document(row, "One bed for 3.5 million monthly.")
    s.rows[r.key] = r

    async def unavailable(*args):
        raise httpx.ReadTimeout("test")

    s.model.local = unavailable
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    assert not report["leads"]
    assert report["uncertain"][0].review_reason


async def test_compact_reads_grounded_candidate_before_shorter_uncertain_one(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    s = scenario(["ROOM"])
    visited = []

    async def infer(task, data, schema):
        if task == "local_screen":
            return {
                k: (
                    {"kind": "UNIT", "quote": "Flat"}
                    if "Flat" in v
                    else {"kind": "UNCERTAIN", "quote": ""}
                )
                for k, v in data.items()
            }, {}
        visited.append(data["text"])
        return {
            "offers": [],
            "coverage": "",
            "charges": "UNKNOWN",
            "per_unit": None,
            "per_person": None,
        }, {}

    s.model.local = infer
    for i, body in enumerate(["3.5 million monthly", "Flat 3.5 million monthly with kitchen"]):
        row = lead(url=f"https://trohanoi.com/ha-noi/area/place.{i}", floor_area_m2=25)
        (r,) = await s.read_document(row, body)
        s.rows[r.key] = r
    await s.verify_pending(opportunistic=False)
    assert visited[0] == "Flat 3.5 million monthly with kitchen"


async def test_solo_bed_is_eligible_only_if_requested_and_does_not_prove_whole_rent():
    s = scenario(["SHARED_ROOM"])
    body = "Bunk 3.5 million monthly"
    row = lead(floor_area_m2=26)

    async def local(task, data, schema):
        assert task == "local_offers"
        return {
            "offers": [
                {
                    "unit": "Bunk",
                    "rent_quote": body,
                    "period": "monthly",
                    "monthly_vnd": 3500000,
                    "state": "SHARE",
                    "exception": None,
                }
            ],
            "coverage": "",
            "charges": "UNKNOWN",
            "per_unit": None,
            "per_person": None,
        }, {}

    s.model.local = local
    (r,) = await s.read_document(row, body)
    s.rows[r.key] = r
    await s.verify_pending(opportunistic=False)
    (item,) = s.snapshot()[0]["leads"]
    assert item.match_group == "NEEDS_VERIFICATION"
    assert item.unit_scope_pending and item.published_property_type == "SHARED_ROOM"
    assert all(f.status != "PASS" for f in item.criteria_findings if f.field == "budget.max")


def test_per_person_utilities_do_not_change_open_rent():
    book = Inventory.model_validate(
        {
            "offers": [
                {
                    "unit": "Room",
                    "rent_quote": "3.5 million monthly",
                    "period": "monthly",
                    "monthly_vnd": 3500000,
                    "state": "OPEN",
                    "exception": "Water per person",
                    "exception_kind": "FEE",
                }
            ],
            "coverage": "",
            "charges": "UNKNOWN",
            "per_unit": None,
            "per_person": None,
        }
    )
    assert select_offer(book, lead(), "Room 3.5 million monthly. Water per person.")[0]
