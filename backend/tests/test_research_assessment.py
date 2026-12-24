import pytest

from app.research_assessment import ManualListing, assess_listing


@pytest.mark.parametrize(
    ("text", "quote", "amount", "expected"),
    [
        ("8 triệu", "8 triệu", 3_500_000, "UNKNOWN"),
        ("18.250.000 VND", "8.250.000 VND", 8_250_000, "UNKNOWN"),
        ("8 triệu, cọc 3,5 triệu", "3,5 triệu", 3_500_000, "UNKNOWN"),
        ("tám triệu", "tám triệu", 3_500_000, "UNKNOWN"),
        ("3.750.000 VND", "3.750.000 VND", 3_750_000, "PASS"),
        ("3,75 triệu/tháng", "3,75 triệu/tháng", 3_750_000, "PASS"),
        ("8 triệu", "8 triệu", 8_000_000, "FAIL"),
        ("3,75 triệu/đêm", "3,75 triệu", 3_750_000, "UNKNOWN"),
        ("3,75 triệu/tháng/người", "3,75 triệu/tháng", 3_750_000, "UNKNOWN"),
        ("Giá: 8.000.000; đặt trước 3,75 triệu", "3,75 triệu", 3_750_000, "UNKNOWN"),
        ("3,75 triệu/2 đêm", "3,75 triệu", 3_750_000, "UNKNOWN"),
        ("3,75 triệu/1 tháng", "3,75 triệu", 3_750_000, "PASS"),
        ("7\u202f850 nghìn/tháng", "850 nghìn", 850_000, "UNKNOWN"),
        ("3\u202f750\u202f000 ₫/tháng", "3\u202f750\u202f000 ₫", 3_750_000, "PASS"),
    ],
)
def test_price_requires_numeric_evidence(text, quote, amount, expected):
    listing = ManualListing.model_validate(
        {
            "source_text": text,
            "price": {
                "quote": quote,
                "lower_vnd": amount,
                "upper_vnd": amount,
                "period": "MONTH",
                "basis": "WHOLE_UNIT",
                "cost_scope": "RENT_ONLY",
            },
        }
    )
    profile = {
        "versions": {"current_search": 1, "persistent": 0},
        "profile": {
            "unresolved_notes": [],
            "items": {
                "budget.max": {"value": 4_000_000, "state": "KNOWN", "strength": "HARD"},
                "budget.cost_scope": {"value": "RENT_ONLY", "state": "KNOWN"},
            },
        },
    }
    result = assess_listing(profile, listing)
    assert result.criteria[0].verdict == expected
    if expected == "UNKNOWN":
        assert result.group == "NEEDS_VERIFICATION"


@pytest.mark.parametrize(
    ("scope", "facts", "strength", "verdict", "group"),
    [
        (
            "RENT_ONLY",
            {"lower_vnd": 4_999_999, "upper_vnd": 5_000_000},
            "HARD",
            "PASS",
            "MATCHES_PROVIDED_DATA",
        ),
        (
            "RENT_ONLY",
            {"lower_vnd": 5_000_001, "upper_vnd": None},
            "HARD",
            "FAIL",
            "DOES_NOT_MATCH",
        ),
        (
            "RENT_ONLY",
            {"lower_vnd": 4_200_000, "upper_vnd": None},
            "HARD",
            "UNKNOWN",
            "NEEDS_VERIFICATION",
        ),
        (
            "RENT_ONLY",
            {"lower_vnd": 4_200_000, "upper_vnd": 5_300_000},
            "HARD",
            "UNKNOWN",
            "NEEDS_VERIFICATION",
        ),
        ("RENT_ONLY", {"basis": "PER_PERSON"}, "HARD", "UNKNOWN", "NEEDS_VERIFICATION"),
        ("RENT_ONLY", {"period": "WEEK"}, "HARD", "UNKNOWN", "NEEDS_VERIFICATION"),
        ("TOTAL_COST", {}, "HARD", "UNKNOWN", "NEEDS_VERIFICATION"),
        (None, {}, "HARD", "UNKNOWN", "NEEDS_VERIFICATION"),
        (
            "RENT_ONLY",
            {"lower_vnd": 5_300_000, "upper_vnd": 5_300_000},
            "SOFT",
            "FAIL",
            "SUGGESTION",
        ),
        ("RENT_ONLY", {}, None, "PASS", "SUGGESTION"),
    ],
)
def test_budget_classification(scope, facts, strength, verdict, group):
    items = {"budget.max": {"state": "KNOWN", "value": 5_000_000, "strength": strength}}
    if scope:
        items["budget.cost_scope"] = {"state": "KNOWN", "value": scope, "strength": None}
    lower = facts.get("lower_vnd", 4_250_000)
    upper = facts.get("upper_vnd", 4_250_000)
    quote = f"{lower} VNĐ"
    if upper is not None and upper != lower:
        quote += f" – {upper} VNĐ"
    case = ManualListing.model_validate(
        {
            "source_text": f"Giá thuê {quote}/tháng",
            "price": {
                "lower_vnd": 4_250_000,
                "upper_vnd": 4_250_000,
                "period": "MONTH",
                "basis": "WHOLE_UNIT",
                "cost_scope": "RENT_ONLY",
                "quote": quote,
                **facts,
            },
        }
    )
    assessment = assess_listing(
        {
            "versions": {"persistent": 2, "current_search": 3},
            "profile": {"items": items, "unresolved_notes": []},
        },
        case,
    )
    assert assessment.group == group
    assert assessment.criteria[0].verdict == verdict


@pytest.mark.parametrize(
    ("level", "group"),
    [
        ("SOFT", "MATCHES_PROVIDED_DATA"),
        ("HARD", "NEEDS_VERIFICATION"),
        (None, "NEEDS_VERIFICATION"),
    ],
)
def test_condition_severity_changes_match_certainty_without_removing_suggestions(level, group):
    listing = ManualListing(source_text="Room", property_type={"value": "ROOM", "quote": "Room"})
    result = assess_listing(
        {
            "versions": {"current_search": 0, "persistent": 0},
            "profile": {
                "items": {
                    "property_type": {"state": "KNOWN", "strength": "HARD", "value": ["ROOM"]}
                },
                "unresolved_notes": [
                    {"text": "A condition", "strength": level, "state": "UNRESOLVED"},
                    {"text": "Resolved", "strength": "HARD", "state": "RESOLVED"},
                ],
            },
        },
        listing,
    )
    assert result.group == group
    assert result.unresolved_note_count == 1


def test_unsupported_hard_and_notes_prevent_a_match_without_changing_scope():
    listing = ManualListing(
        source_text="Phòng trọ", property_type={"value": "ROOM", "quote": "Phòng trọ"}
    )
    profile = {
        "versions": {"persistent": 2, "current_search": 3},
        "profile": {
            "items": {
                "property_type": {"state": "KNOWN", "value": ["ROOM"], "strength": "HARD"},
                "commute.max": {"state": "KNOWN", "value": 19, "strength": "HARD"},
                "amenities.balcony": {"state": "INDIFFERENT", "value": None, "strength": None},
            },
            "unresolved_notes": [{"state": "UNRESOLVED", "text": "Chỉ nếu được nuôi mèo."}],
        },
    }
    result = assess_listing(profile, listing)
    assert result.group == "NEEDS_VERIFICATION"
    assert [(c.field, c.verdict) for c in result.criteria] == [
        ("property_type", "PASS"),
        ("commute.max", "UNKNOWN"),
    ]
    assert result.unresolved_note_count == 1


def test_explicit_closed_range_accepts_a_from_prefix_and_rejects_an_open_end():
    from app.rent_evidence import supports_bounds

    quote = "từ 3,15 triệu đến 3,85 triệu"
    assert supports_bounds(quote + "/tháng", quote, 3_150_000, 3_850_000)
    assert not supports_bounds(quote + "+/tháng", quote, 3_150_000, 3_850_000)


@pytest.mark.parametrize(
    ("quote", "lower", "upper"),
    [
        ("3,15–3,85 triệu/tháng", 3_150_000, 3_850_000),
        ("2.750.000 – 3.250.000 đồng/tháng", 2_750_000, 3_250_000),
    ],
)
def test_shared_currency_ranges_require_both_endpoints(quote, lower, upper):
    from app.rent_evidence import supports_bounds

    assert supports_bounds(quote, quote, lower, upper)
    assert not supports_bounds(quote, quote, upper, upper)
    assert not supports_bounds(quote, quote, lower, lower)


@pytest.mark.parametrize("grouping", [",", ".", " ", "\u00a0", "\u202f"])
def test_currency_round_trip_rejects_changed_digits(grouping):
    from app.rent_evidence import supports_bounds

    for rent in (1_001_011, 2_009_900, 9_999_999, 10_123_456):
        quote = f"{rent:,}".replace(",", grouping) + " VNĐ/tháng"
        assert supports_bounds(quote, quote, rent, rent)
        assert not supports_bounds(quote, quote, rent - 1, rent - 1)
