import time
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.listing_evidence import Lead
from app.research_intelligence import ResearchModel
from app.research_matching import assess_leads
from app.research_reassessment import eligible_report, evidence_version
from app.research_scheduler import Action, Search

RENT = "Thuê trọn phòng 3,5 triệu/tháng."
FEE = "Phí duy nhất là 140 nghìn đồng mỗi người mỗi tháng."
TEXT = RENT + " " + FEE


def lead(**kw):
    return Lead(
        **(
            {
                "source": "Trọ Hà Nội",
                "title": "Tin cho thuê",
                "price_quote": "3,5 triệu",
                "rent_vnd": 3500000,
                "published_monthly_vnd": 3500000,
                "observed_at": datetime.now(UTC),
                "url": "https://trohanoi.com/ha-noi/area/room.abc",
                "price_locator": "offers.priceSpecification",
                "evidence": "UNCERTAIN_DETAIL",
            }
            | kw
        )
    )


def known(value, **kw):
    return dict(state="KNOWN", value=value, **kw)


def assess(row, count, limit=3700000):
    items = {
        "budget.max": known(3600000, strength="HARD", cost_scope="RENT_ONLY"),
        "budget.total_max": known(limit, strength="HARD", cost_scope="TOTAL_COST"),
    }
    if count:
        items["occupant_count"] = known(count)
    return {
        x.field: x.status for x in assess_leads([row], {"items": items}, "")[0].criteria_findings
    }


async def audited(basis="PERSON", confirmed="PERSON", complete=FEE, **changes):
    if "complete_flag" in changes:
        changes["complete"] = changes.pop("complete_flag")

    async def local(task, data, schema):
        if task == "local_terms":
            return {
                "rent": "EXACT_UNIT",
                "period": "tháng",
                "dwelling": "phòng",
                "choice": 1,
                "fees": [{"quote": FEE, "number": "140", "scale": 1000, "basis": basis}],
                "completeness": complete,
            }, {}
        assert task == "local_check" and "basis" not in data
        return (
            {
                "whole_month": True,
                "choice": 1,
                "base_rent_vnd": 3500000,
                "complete": True,
                "extra_per_unit_vnd": 140000 if confirmed == "UNIT" else 0,
                "extra_per_person_vnd": 140000 if confirmed == "PERSON" else 0,
            }
            | changes
        ), {}

    model = ResearchModel(None, local=local)
    return (await model.read_terms(lead(), TEXT))[0]


async def test_cost_scope_and_count_are_recomputed_from_verified_amounts():
    row = await audited()
    assert assess(row, 2)["budget.max"] == "PASS"
    assert assess(row, 2)["budget.total_max"] == "DIFFERS"
    assert assess(row, 2, 3780000)["budget.total_max"] == "PASS"
    assert assess(row, 1)["budget.total_max"] == "PASS"
    assert assess(row, None)["budget.total_max"] == "UNKNOWN"


async def test_disputed_fee_or_missing_evidence_never_becomes_free():
    for row in [
        await audited(basis="UNIT"),
        await audited(complete=""),
        await audited(complete="not there"),
        await audited(complete=FEE, complete_flag=False),
    ]:
        assert assess(row, 1)["budget.max"] == "PASS"
        assert assess(row, 1)["budget.total_max"] != "PASS"


async def test_conditional_rent_cannot_be_verified_by_one_reader():
    assert assess(await audited(whole_month=False), 2)["budget.max"] == "UNKNOWN"
    assert assess(await audited(base_rent_vnd=None), 2)["budget.max"] == "UNKNOWN"


async def test_model_failure_does_not_fall_back_to_cloud_or_free_fees():
    async def fail(*args):
        raise TimeoutError

    async def forbidden(*args):
        pytest.fail("cloud")

    (row,) = await ResearchModel(None, local=fail, ask=forbidden).read_terms(lead(), TEXT)
    assert assess(row, 1)["budget.max"] == "UNKNOWN"


async def test_fee_scale_mismatch_does_not_erase_rent_or_manufacture_zero():
    row = await audited(extra_per_person_vnd=140)
    assert assess(row, 2)["budget.max"] == "PASS"
    assert assess(row, 2)["budget.total_max"] == "UNKNOWN"
    assert row.person_fee_vnd == 0 and not row.fee_coverage_quote


def test_unknown_anchor_never_auto_routes_to_a_specific_city(monkeypatch):
    monkeypatch.delenv("F02_WEB_SEARCH_URL", raising=False)
    name = "Đại học chưa định vị ZX"
    s = Search(None, name, {"items": {"location.anchor": known(name)}}, "evidence", None, None)
    s.locality, s.city = name, None
    s.seed_sources()
    tasks = [a for queue in s.queue.values() for a in queue]
    assert not any(a.op == "directory" for a in tasks)
    assert any(a.op == "eno" and a.text_search and a.target == name for a in tasks)
    assert s.coverage_issue


def test_geography_strength_not_rewritten_by_retrieval():
    for strength, expected in (("HARD", 0), ("SOFT", 1)):
        doc = {
            "items": {
                "location.area": known("Hà Nội", strength=strength),
                "floor_area.min": known(20, strength="HARD"),
            }
        }
        s = Search(None, "Hà Nội", doc, "evidence", None, None)
        row = lead(published_region="Hải Phòng", floor_area_m2=25)
        s.rows[row.key] = row
        report, *_ = s.snapshot()
        assert len(report["leads"]) == expected


def test_no_reassessment_button_for_unsupported_or_duplicate_records():
    row = lead()
    job = SimpleNamespace(
        status="COMPLETED",
        expires_at=time.time() + 1000,
        report={"schema_version": 2, "evidence_policy": evidence_version()},
    )
    for rows, can in (
        ([row, row], False),
        ([row.model_copy(update={"source": "other"})], False),
        ([row], True),
    ):
        job.report["leads"] = [r.model_dump(mode="json") for r in rows]
        assert eligible_report(job, time.time()) == can


async def test_evidence_uses_local_only_and_closed_choices(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "unused-test")
    doc = {
        "items": {
            "location.area": known("Quy Nhơn", strength="HARD"),
            "property_type": known(["ROOM", "HOUSE"], strength="SOFT"),
        }
    }
    s = Search(None, "Quy Nhơn", doc, "evidence", None, None)
    assert s.model and not s.model.ask
    s.seed()

    async def model(task, data, schema):
        assert task == "local_route"
        assert data["preferences"]["property_type"]["value"] == ["ROOM", "HOUSE"]
        return {"choice": 1000}, {}

    s.model.local = model
    s.steps = [{"operation": "eno", "status": "OK"}]
    s.enqueue(Action("eno", "eno", "Quy Nhơn", "eno.vn", offset=20))
    await s.replan(s.snapshot()[0], {"detail": 4, "discovery": 2})
    assert len(s.model.events) == 1
    assert all("Quy Nhơn" in a.target for q in s.queue.values() for a in q if a.op == "eno")


async def test_monthly_and_deposit_same_number_need_agreement_on_rent_span():
    body = RENT + " Cọc 3,5 triệu một lần."

    async def run(choice):
        async def local(task, data, schema):
            if task == "local_terms":
                return {
                    "rent": "EXACT_UNIT",
                    "period": "tháng",
                    "dwelling": "phòng",
                    "choice": 1,
                    "fees": [],
                    "completeness": "",
                }, {}
            return {
                "whole_month": True,
                "choice": choice,
                "base_rent_vnd": 3500000,
                "complete": False,
                "extra_per_unit_vnd": None,
                "extra_per_person_vnd": None,
            }, {}

        return (await ResearchModel(None, local=local).read_terms(lead(), body))[0]

    assert (await run(1)).detail_price_quote == RENT.rstrip(".")
    assert (await run(2)).evidence == "UNCERTAIN_DETAIL"


@pytest.mark.parametrize("raw,accepted", [("180.000", True), ("180,00", False), ("80.000", False)])
async def test_grouped_charge_needs_independent_vnd_amount(raw, accepted):
    quote = "Phí bắt buộc 180.000 đồng mỗi người hàng tháng."

    async def local(task, data, schema):
        if task == "local_terms":
            return {
                "rent": "EXACT_UNIT",
                "period": "tháng",
                "dwelling": "phòng",
                "choice": 1,
                "fees": [{"quote": quote, "number": raw, "scale": 1, "basis": "PERSON"}],
                "completeness": "",
            }, {}
        return {
            "whole_month": True,
            "choice": 1,
            "base_rent_vnd": 3500000,
            "complete": False,
            "extra_per_unit_vnd": None,
            "extra_per_person_vnd": 180000,
        }, {}

    row = (await ResearchModel(None, local=local).read_terms(lead(), RENT + " " + quote))[0]
    assert row.person_fee_vnd == (180000 if accepted else 0)
    assert assess(row, 2)["budget.total_max"] == ("DIFFERS" if accepted else "UNKNOWN")


async def test_fee_conflict_cannot_retain_proof_of_total():
    from app.research_identity import consolidate

    row = await audited()
    merged = consolidate([row, row.model_copy(update={"person_fee_vnd": 180000})])[0]
    assert not merged.fee_coverage_quote
    assert assess(merged, 2)["budget.total_max"] == "CONFLICT"


@pytest.mark.parametrize(
    "source_url,valid",
    [("https://eno.vn/listings/alpha", True), ("https://example.org/listings/alpha", False)],
)
async def test_mcp_detail_requires_matching_publisher_and_read_identity(source_url, valid):
    row = lead(
        source="eno.vn",
        publication_id="alpha",
        url=source_url,
        price_locator="eno card + detail.price / price_unit",
    )

    async def local(task, data, schema):
        if task == "local_terms":
            return {
                "rent": "EXACT_UNIT",
                "period": "tháng",
                "dwelling": "phòng",
                "choice": 1,
                "fees": [],
                "completeness": "",
            }, {}
        return {
            "whole_month": True,
            "choice": 1,
            "base_rent_vnd": 3500000,
            "complete": False,
            "extra_per_unit_vnd": None,
            "extra_per_person_vnd": None,
        }, {}

    result = (await ResearchModel(None, local=local).read_terms(row, RENT))[0]
    assert (result.evidence == "MONTHLY_MENTION") is valid


def test_ambiguous_locality_can_read_matching_directory_without_claiming_region():
    from app import publisher_locality

    # Pick an actual cross-province homonym with a historical district.
    from app import research_pilot as pilot

    region = pilot.PORTAL_REGION
    name = next(
        key
        for key in sorted(publisher_locality._DISTRICTS[region])
        if len(publisher_locality._PARENTS[key]) > 1
        and publisher_locality.split_area(key)[1] is None
    )
    doc = {"items": {"location.area": known(name, strength="HARD")}}
    search = Search(None, name, doc, "evidence", None, None)
    search.seed_sources()
    assert any(a.op == "directory" for tasks in search.queue.values() for a in tasks)
    assert search.city is None and search.coverage_issue == "UNRESOLVED_REGION"
    for actual in [region, "unrelated"]:
        row = lead(
            published_region=actual, published_district=name, url="https://example.com/" + actual
        )
        search.rows[row.key] = row
    result = search.snapshot()[0]
    assert [x.published_region for x in result["leads"]] == [region]
    assert result["leads"][0].match_group == "NEEDS_VERIFICATION"
    assert result["leads"][0].criteria_findings[0].status == "UNKNOWN"


async def test_corrected_price_must_agree_with_independent_amount():
    row = await audited(base_rent_vnd=3900000)
    assert assess(row, 1)["budget.max"] == "UNKNOWN"
    assert not row.fee_coverage_quote


async def test_mcp_undersized_unit_stays_excluded_even_without_model(monkeypatch):
    from app import research_eno

    url = "https://eno.vn/listings/test"
    title = "Studio 20 m²"

    async def read(*_):
        return {
            "listing": {
                "id": "sample",
                "url": url,
                "status": "active",
                "subcategory": "room-rental",
                "price": 3500000,
                "price_unit": "VND/month",
                "listing_type": "rent",
                "title": title,
                "city": "Đà Nẵng",
                "district": "Sơn Trà",
                "description": "Area: 20 m²",
                "posted_at": "2025-01-01T00:00:00Z",
            }
        }

    monkeypatch.setattr(research_eno, "eno_read", read)
    doc = {
        "items": {
            "floor_area.min": known(30, strength="HARD"),
            "location.area": known("Đà Nẵng", strength="HARD"),
        }
    }
    s = Search(None, "Đà Nẵng", doc, "evidence", None, None)
    s.model.local = None
    s.rows[url] = lead(
        source="eno.vn",
        publication_id="sample",
        title=title,
        published_property_type="ROOM",
        url=url,
    )
    outcome = await s.execute(
        Action("eno_detail", "d", url, "eno.vn", "detail", ("Đà Nẵng", "Sơn Trà")), None
    )
    result = Lead.model_validate(outcome["rows"][0])
    assert result.floor_area_m2 == 20 and result.posted_on is not None
    s.rows[url] = result
    assert not s.snapshot()[0]["leads"]


async def test_title_checks_survive_structured_mode_and_sensitive_title_is_never_sent():
    s = Search(None, "", {"items": {}}, "evidence", None, None)
    calls = []

    async def local(task, data, schema):
        calls.append(data.get("title"))
        return {}, {}

    s.model.local = local
    row = lead(title="Studio 20 m²", floor_area_m2=40)
    checked = (await s.read_document(row, RENT))[0]
    assert checked.floor_area_m2 is None and "floor_area.min" in checked.conflicting_fields
    assert calls == [row.title]
    await s.read_document(lead(title="a@example.invalid"), RENT)
    assert len(calls) == 1


async def test_evidence_tabular_ranges_do_not_transfer_features():
    s = Search(None, "", {"items": {}}, "evidence", None, None)
    row = lead(range_card=True, price_quote="2–6 triệu/tháng", published_monthly_vnd=None)
    lines = ["G8 | 20 m² | 3 triệu/tháng", "G9 | 32 m² | 5 triệu/tháng"]
    for order in (lines, lines[::-1]):
        offers = await s.read_document(row, "\n".join(order))
        assert {o.room_code: (o.floor_area_m2, o.rent_vnd) for o in offers} == {
            "G8": (20, 3000000),
            "G9": (32, 5000000),
        }
    assert not await s.read_document(row, "\n".join(lines + ["Chỉ áp dụng trong tháng đầu"]))


async def test_missing_candidate_reference_is_not_a_vote():
    async def local(task, data, schema):
        if task == "local_terms":
            return {
                "rent": "EXACT_UNIT",
                "period": "tháng",
                "dwelling": "phòng",
                "fees": [],
                "completeness": "",
            }, {}
        raise AssertionError("Missing citation did not stop model dispatch")

    row = (await ResearchModel(None, local=local).read_terms(lead(), RENT))[0]
    assert row.evidence == "UNCERTAIN_DETAIL"


@pytest.mark.parametrize("order", [True, False])
async def test_two_monthly_units_cannot_borrow_card_price_even_if_both_models_agree(order):
    lines = [RENT, "Studio B giá 6 triệu/tháng."]

    async def local(task, data, schema):
        if task == "local_terms":
            return {
                "choice": 1,
                "rent": "EXACT_UNIT",
                "period": "tháng",
                "dwelling": "phòng",
                "fees": [],
                "completeness": "",
            }, {}
        return {
            "choice": 1,
            "whole_month": True,
            "base_rent_vnd": 3500000,
            "complete": False,
            "extra_per_unit_vnd": None,
            "extra_per_person_vnd": None,
        }, {}

    body = " ".join(lines if order else lines[::-1])
    row = (await ResearchModel(None, local=local).read_terms(lead(), body))[0]
    assert row.evidence != "MONTHLY_MENTION"


async def test_untethered_monthly_number_is_not_a_whole_unit_citation():
    async def local(task, data, schema):
        if task == "local_terms":
            answer = {
                "rent": "EXACT_UNIT",
                "period": "tháng",
                "choice": 1,
                "fees": [],
                "completeness": "",
            }
            answer["dwelling"] = "studio"
            return answer, {}
        return {
            "choice": 1,
            "whole_month": True,
            "base_rent_vnd": 3500000,
            "complete": False,
            "extra_per_unit_vnd": None,
            "extra_per_person_vnd": None,
        }, {}

    row = (
        await ResearchModel(None, local=local).read_terms(
            lead(title="Studio"), "Giá thuê 3,5 triệu/tháng."
        )
    )[0]
    assert row.evidence == "UNCERTAIN_DETAIL"


def test_funnel_by_source_keeps_ambiguous_region_separate_from_price():
    search = Search(
        None,
        "Tây Hồ",
        {"items": {"location.area": known("Tây Hồ", strength="HARD")}},
        "normalized",
        None,
        None,
    )
    search.seed_sources()
    for idx, source in enumerate(["test one", "test two"]):
        row = lead(
            source=source,
            url=f"https://example.com/{idx}",
            published_region="Hà Nội",
            published_district="Tây Hồ",
        )
        search.rows[row.key] = row
    search.totals["discovery only"].update(ok=1, cards=4)
    report = search.snapshot()[0]
    audit = report["audit"]
    seen = audit["by_source"]["discovery only"]
    assert seen["cards_seen"] == 4 and seen["observations"] == seen["assessed"] == 0
    assert len(audit["region_options"]) > 1 and "Hà Nội" in audit["region_options"]
    assert audit["hard_offers"] == report["summary"]["matched"] == 0
    for source in ("test one", "test two"):
        counts = audit["by_source"][source]
        assert counts["assessed"] == counts["ambiguous_region"] == 1
        assert counts["excluded"] == counts["matched"] == 0
        assert counts["missing_by_field"]["location.area"] == 1
    assert "example.com" not in str(audit)


@pytest.mark.parametrize("ablate,winner", [(None, "/1"), ("schedule", "/0")])
def test_priority_does_not_spend_last_detail_on_known_conflict(ablate, winner):
    from app.listing_evidence import Lead

    search = Search(
        None,
        "",
        {"items": {"floor_area.min": known(24, strength="HARD")}},
        "normalized",
        None,
        ablate,
    )
    for idx, conflicts in enumerate([["floor_area.min"], []]):
        url = f"https://example.com/{idx}"
        card = Lead(
            source="test",
            title="Studio",
            url=url,
            price_quote="3 triệu",
            rent_vnd=3000000,
            evidence="CARD_ONLY",
            conflicting_fields=conflicts,
        )
        search.rows[url] = card
        search.enqueue(Action("portal_detail", "area", url, "test", "detail"))
    search.snapshot()
    assert search.choose({"detail": 1, "discovery": 0}).target.endswith(winner)
    assert all(row.evidence == "CARD_ONLY" for row in search.rows.values())


async def test_frozen_observations_match_after_restarting_scheduler():
    from app.research_actions import _Result
    from app.research_reads import PublisherReads

    rows = [lead(url=f"https://example.org/room/{i}") for i in range(2)]
    cache = {}
    requests = []
    hooks = SimpleNamespace(
        previous_model_work=lambda: ([], {}),
        checkpoint=cache.__setitem__,
        cached=cache.get,
        partial=lambda report: None,
    )

    async def run(*, interrupt=False):
        search = Search(None, "", {"items": {}}, "normalized", hooks, None)
        actions = [Action("portal_detail", "area", r.url, r.source, "detail") for r in rows]

        async def execute(action, reads):
            if interrupt and action == actions[1]:
                raise InterruptedError
            requests.append(action.target)
            reads.remaining["detail"] -= 1
            reads.actions.append({"kind": "detail", "status": 200})
            return _Result(rows=[rows[actions.index(action)]]).checkpoint(action.op)

        def seed():
            for a in actions:
                search.enqueue(a)

        search.seed = seed
        search.execute = execute
        return await search.run(PublisherReads(None, discovery_budget=0, detail_budget=2), None)

    normal = await run()
    cache.clear()
    requests.clear()
    with pytest.raises(InterruptedError):
        await run(interrupt=True)
    assert len(cache) == 1
    restored = await run()
    assert [s["replay"] for s in restored["scheduler"]["steps"]] == [True, False]
    assert requests == [r.url for r in rows]
    assert restored["audit"]["assessed"] == 2
    for name in ("audit", "summary", "leads", "uncertain", "stop_reason"):
        assert restored[name] == normal[name]
