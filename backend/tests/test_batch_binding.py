"""Publisher evidence, not ranking or an ad-specific prompt, is the test oracle."""

import pytest
from test_evidence_engine import lead
from test_source_scope import example

from app.research_binding import indexed_packet
from app.research_queue import indexed_schema


def test_each_response_is_constrained_to_lines_from_its_own_ad():
    packet = indexed_packet({"ad1": "Room", "ad2": "Room. Other info."})
    schema = indexed_schema(packet).model_json_schema()
    for name, lines in packet.items():
        ref = schema["properties"][name]["$ref"].split("/")[-1]
        assert schema["$defs"][ref]["properties"]["line"]["enum"] == list(map(int, lines))


@pytest.mark.parametrize("verdict", ["CONFLICT", "UNCLEAR", "timeout", "invalid"])
async def test_catalog_negative_abstention_and_failure_do_not_grant_a_rank(monkeypatch, verdict):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    s = example()

    async def infer(task, data, schema):
        if task == "local_tenure":
            return {k: "DWELLING" for k in data}, {}
        if task == "local_screen":
            return {key: {"kind": "UNIT", "quote": "Flat for lease"} for key in data}, {}
        if task == "local_catalog":
            if verdict == "timeout":
                raise TimeoutError
            return {key: verdict for key in data}, {}
        raise AssertionError("no amount or billing evidence for a detailed read")

    s.model.local = infer
    for i in range(2):
        (row,) = await s.read_document(typed(i), "Flat for lease.")
        s.rows[row.key] = row
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    assert not report["leads"]
    assert len(report["uncertain"]) == 2
    assert [e["task"] for e in s.model.events].count("local_catalog") == 1


async def test_replay_keeps_only_closed_verdicts_for_identical_packets(monkeypatch):
    from app.research_intelligence import ResearchModel
    from app.research_queue import catalog_schema

    class Journal:
        def __init__(self):
            self.records = {}

        def reserve_model(self, task, key):
            return True

        def complete_model(self, event, receipt):
            self.records[event["key"]] = receipt

    journal = Journal()
    calls = []

    async def ask(task, data, schema):
        calls.append(task)
        return {"ad1": "NONE" if len(calls) == 1 else "CONFLICT"}, {}

    async def read(text):
        reader = ResearchModel(journal, local=ask)
        reader.receipts = dict(journal.records)
        data = {"ad1": text}
        result = await reader.call("local_catalog", data, catalog_schema(tuple(data)), lambda x: x)
        return result.ad1

    assert await read("private apartment") == "NONE"
    assert await read("private apartment") == "NONE"
    assert await read("private apartment, rent is per guest") == "CONFLICT"
    assert calls == ["local_catalog", "local_catalog"]
    assert "apartment" not in str(journal.records)


async def test_structured_batch_is_not_forced_to_invent_price_lines(monkeypatch):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    s = example()
    rows = [typed(i) for i in range(5)]
    for row in rows:
        (item,) = await s.read_document(
            row, f"Apartment in building {row.publication_id}. Contact for availability."
        )
        s.rows[row.key] = item

    async def infer(task, data, schema):
        if task == "local_vacancy":
            return {k: "BLOCKED" if "q4" in v else "UNSTATED" for k, v in data.items()}, {}
        if task == "local_tenure":
            return dict(
                zip(data, ["DWELLING", "DWELLING", "SHARED", "UNAVAILABLE", "DWELLING"])
            ), {}
        if task == "local_catalog":
            return {k: "CONFLICT" if "q1" in v else "NONE" for k, v in data.items()}, {}
        raise AssertionError(task)

    s.model.local = infer
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    assert {r.key for r in report["leads"]} == {rows[0].key}
    assert report["leads"][0].availability == "UNCONFIRMED"
    assert not report["summary"]["matched"]
    assert len(s.model.events) == 3


@pytest.mark.parametrize(
    "body",
    [
        "Room 2.5–3.5 million monthly",
        "Room 3.5 to 4.6 million monthly",
        "Room 3.5 million monthly, or 6 million for a family",
    ],
)
def test_a_range_is_not_a_single_quoted_amount(body):
    from app.research_queue import unique_card_amount

    assert not unique_card_amount(lead(), body)


def typed(i):
    return lead(
        title="Private flat",
        source="eno.vn",
        url=f"https://eno.vn/listings/q{i}",
        published_property_type="APARTMENT",
        publication_id=f"q{i}",
        property_type_locator="eno listing.subcategory",
        price_locator="eno card + detail.price / price_unit",
        floor_area_m2=30,
    )


@pytest.mark.parametrize("reverse", [True, False])
async def test_two_distinct_signals_recover_only_provisional_monthly_cards(monkeypatch, reverse):
    monkeypatch.setenv("F02_READER_POLICY", "compact")
    s = example()
    texts = [
        "Flat with garden on 8th Avenue",
        "Flat with balcony, 30 m²",
        "Flat with a bed to share",
        "Flat now rents for 6.500.000 monthly",
        "Flat with revised terms",
        "Flat with a terrace",
    ]
    rows = [typed(i) for i in range(len(texts))]
    rows[-1] = rows[-1].model_copy(update={"property_type_locator": None})
    for i in reversed(range(len(rows))) if reverse else range(len(rows)):
        (row,) = await s.read_document(rows[i], texts[i])
        s.rows[row.key] = row

    async def infer(task, data, schema):
        if task == "local_tenure":
            return {k: "DWELLING" for k in data}, {}
        if task == "local_screen":
            return {
                k: {"quote": text.splitlines()[-1], "kind": "SHARE" if texts[2] in text else "UNIT"}
                for k, text in data.items()
            }, {}
        if task == "local_vacancy":
            return {k: "UNSTATED" for k in data}, {}
        if task == "local_catalog":
            return {k: "CONFLICT" if texts[4] in text else "NONE" for k, text in data.items()}, {}
        return {
            "offers": [],
            "coverage": "",
            "charges": "UNKNOWN",
            "per_unit": None,
            "per_person": None,
        }, {}

    s.model.local = infer
    await s.verify_pending(opportunistic=False)
    report = s.snapshot()[0]
    assert {r.key for r in report["leads"]} == {rows[0].key, rows[1].key}
    for row in report["leads"]:
        assert row.match_group == "NEEDS_VERIFICATION"
        assert row.evidence == "UNCERTAIN_DETAIL"
        assert any(f.field == "budget.max" and f.status == "UNKNOWN" for f in row.criteria_findings)
    assert len(s.model.events) <= 3
    assert s.model.outcomes[rows[0].key] == "PUBLISHED_ONLY"
