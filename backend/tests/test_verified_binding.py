"""The very same publication can satisfy the rent ceiling and fail total cost."""

from datetime import UTC, datetime

import pytest

from app.listing_evidence import Lead
from app.research_intelligence import ResearchModel
from app.research_matching import assess_leads
from app.research_reader import Claim


def card(**extra):
    data = {
        "title": "Loft 32 m²",
        "url": "https://eno.vn/listings/x",
        "source": "eno.vn",
        "publication_id": "x",
        "price_quote": "4250000 VND/month",
        "rent_vnd": 4250000,
        "published_monthly_vnd": 4250000,
        "evidence": "UNCERTAIN_DETAIL",
        "observed_at": datetime.now(UTC),
        "published_property_type": "APARTMENT",
        "property_type_locator": "typed",
    }
    return Lead(**(data | extra))


ROOM = "Loft 32 m² for rent at 4.25 million per month"
PRICE = "Base rent 4.250.000 VND/month"
AREA = "Floor space 32 m²"
CODE = "Unit Z-91"
BODY = f"{ROOM}\n{PRICE}\n{AREA}\n{CODE}"
CLAIMS = [
    {"kind": k, "quote": q, "number": n, "scale": 1, "subject": ""}
    for k, q, n in (("rent", PRICE, "4.250.000"), ("area", AREA, "32"))
]
AUDIT = {
    "scope": "ONE_WHOLE_UNIT",
    "rent_line": 1,
    "price_line": 2,
    "unit": "Loft",
    "period": "per month",
    "area_line": 3,
    "code_line": 4,
    "code": "Z-91",
}


async def read(body=BODY, audit=AUDIT, claims=CLAIMS, **extra):
    calls = []

    async def ask(task, data, schema):
        assert "profile" not in data
        calls.append(task)
        return ({"claims": claims} if task == "read" else audit), {}

    model = ResearchModel(None, ask=ask, sources={"eno.vn"}, review=True)
    result = await model.read(card(**extra), body, attributes=["budget.max"])
    return result, calls


@pytest.mark.asyncio
async def test_bound_whole_offer_never_confirms_total_cost_or_physical_identity():
    (row,), calls = await read()
    assert calls == ["review"]
    assert row.evidence == "MONTHLY_MENTION" and row.detail_price_quote == ROOM
    assert row.floor_area_m2 == 32 and row.area_excerpt == AREA
    assert row.room_code == "Z-91" and row.offer_id and not row.physical_unit
    for scope, expected in [("RENT_ONLY", "MATCHES_LISTING"), ("TOTAL_COST", "NEEDS_VERIFICATION")]:
        doc = {
            "items": {
                "budget.max": {
                    "state": "KNOWN",
                    "strength": "HARD",
                    "value": 4500000,
                    "cost_scope": scope,
                }
            }
        }
        assert assess_leads([row], doc, "")[0].match_group == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "delta",
    [
        {"scope": "UNCLEAR"},
        {"scope": "MULTIPLE"},
        {"unit": "studio"},
        {"period": "per day"},
        {"code": "Z-9"},
        {"code": "91"},
        {"code": "Z"},
        {"price_line": 1},
        {"rent_line": -1},
        {"area_line": 4},
        {"scope": "PER_PERSON"},
        {"rent_line": 0},
        {"unit": ""},
        {"period": ""},
    ],
)
async def test_bad_binding_cannot_create_pass(delta):
    (row,), _ = await read(audit=AUDIT | delta)
    assert row.evidence != "MONTHLY_MENTION" and not row.physical_unit


@pytest.mark.asyncio
async def test_no_sibling_transfer_or_partial_lines_or_conflicting_measures():
    for body in (BODY.replace(ROOM, "Different line"), BODY + "\n" + ROOM):
        (row,), _ = await read(body)
        assert row.evidence != "MONTHLY_MENTION"
    (row,), _ = await read(title="Loft 52 m²")
    assert row.floor_area_m2 is None
    (row,), _ = await read(floor_area_m2=50)
    assert row.floor_area_m2 is None and "floor_area.min" in row.conflicting_fields


@pytest.mark.parametrize("amount", ["4.250.000", "4,250,000", "4 250 000"])
def test_grouped_money(amount):
    line = f"Rate {amount} VND"
    fact = Claim.model_validate(CLAIMS[0] | {"number": amount, "quote": line})
    assert fact.validate_source(line) == 4250000
    for bad in ("4.250,000", "4.25.000", "4..250.000", "4.250.000.0"):
        with pytest.raises(ValueError):
            fact.model_copy(update={"quote": "Rate " + bad, "number": bad}).validate_source(
                "Rate " + bad
            )


@pytest.mark.asyncio
async def test_budget_reserves_paired_read_only_when_price_can_be_grounded():
    calls = []

    async def ask(task, data, schema):
        calls.append(task)
        return ({"claims": CLAIMS if data["body"] == BODY else []} if task == "read" else AUDIT), {}

    model = ResearchModel(None, ask=ask, sources={"eno.vn"}, review=True)
    for n in range(4):
        await model.read(card(), f"Tower {n}, 32 m²", attributes=["budget.max", "floor_area.min"])
    (row,) = await model.read(card(), BODY, attributes=["budget.max", "floor_area.min"])
    assert calls == ["read", "read", "review"] and row.evidence == "MONTHLY_MENTION"


@pytest.mark.asyncio
async def test_numeric_fragments_and_unrelated_counts_are_not_two_prices():
    for other in ["Deposit 4.25", "4.25", "Rate 4 250 000 000 VND/month"]:
        (row,), _ = await read(body=BODY.replace(PRICE, other), claims=[])
        assert row.evidence != "MONTHLY_MENTION"
    for partial in ("4", "250", "000"):
        line = "Rate 4 250 000 VND"
        with pytest.raises(ValueError):
            Claim(kind="rent", quote=line, subject="", number=partial, scale=1).validate_source(
                line
            )


@pytest.mark.asyncio
async def test_only_authorized_documents_may_be_indexed():
    for opts in (
        {"publisher_origin": "Facebook"},
        {"physical_unit": {"provider": "p", "workspace": "w", "unit_id": "a"}},
    ):
        (row,), calls = await read(**opts)
        assert not calls and row.evidence == "UNCERTAIN_DETAIL"
    (row,), _ = await read(conflicting_fields=["budget.max"])
    assert row.evidence == "UNCERTAIN_DETAIL"


@pytest.mark.asyncio
async def test_code_is_scoped_to_the_publication():
    from app.research_identity import consolidate

    (first,), _ = await read()
    (second,), _ = await read(url="https://eno.vn/listings/y", publication_id="y")
    assert first.offer_id != second.offer_id
    assert len(consolidate([first, second])) == 2
    assert len(consolidate([first, first])) == 1
