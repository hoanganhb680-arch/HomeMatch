import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.domain import Mutation, apply_mutation, catalog, merge_profiles

FIRST_UPDATE = datetime(2026, 12, 8, tzinfo=UTC)
SECOND_UPDATE = datetime(2026, 12, 9, tzinfo=UTC)
EMPTY = {"schema_version": 1, "items": {}, "unresolved_notes": []}


def mutation(*operations, scope="CURRENT_SEARCH", unresolved_notes=None):
    return Mutation.model_validate(
        {
            "operation_id": str(uuid4()),
            "scope": scope,
            "expected_versions": {"persistent": 0, "current_search": 0},
            "operations": list(operations),
            "unresolved_notes": unresolved_notes or [],
        }
    )


def apply(document, patch, *, now=FIRST_UPDATE, **context):
    return apply_mutation(
        document, patch, source="FORM_EDIT", evidence_ref="event-1", updated_at=now, **context
    )


def set_value(field, value, **options):
    return {"op": "SET", "field": field, "value": value, **options}


def persistent_default():
    return apply(EMPTY, mutation(set_value("budget.max", 4_000_000), scope="PERSISTENT"))


def test_stores_known_budget_in_vnd_per_month_with_server_metadata():
    document = apply(EMPTY, mutation(set_value("budget.target", 3_000_000, strength="SOFT")))

    assert document["items"]["budget.target"] == {
        "state": "KNOWN",
        "value": 3_000_000,
        "unit": "VND/month",
        "strength": "SOFT",
        "basis": "EXPLICIT",
        "source": "FORM_EDIT",
        "scope": "CURRENT_SEARCH",
        "evidence_ref": "event-1",
        "updated_at": FIRST_UPDATE.isoformat(),
    }


@pytest.mark.parametrize("field", ["budget.max", "commute.max", "floor_area.min"])
def test_upper_or_lower_bound_does_not_imply_requirement_strength(field):
    document = apply(EMPTY, mutation(set_value(field, 30, evidence_text="Phải dưới 30")))
    assert document["items"][field]["strength"] is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("budget.price", 3_000_000),
        ("budget.target", "3000000"),
        ("budget.target", True),
        ("budget.target", -1),
        ("budget.cost_scope", "TAX_ONLY"),
        ("amenities.parking", 1),
        ("location.area", "   "),
    ],
)
def test_rejects_unknown_fields_and_values_outside_their_type_or_range(field, value):
    with pytest.raises(ValueError):
        mutation(set_value(field, value))


def test_effective_prefers_override_and_preserves_its_scope():
    current = apply(EMPTY, mutation(set_value("budget.max", 5_000_000)))

    item = merge_profiles(persistent_default(), current)["items"]["budget.max"]

    assert (item["value"], item["scope"]) == (5_000_000, "CURRENT_SEARCH")


def test_effective_inherits_persistent_default_when_override_is_absent():
    item = merge_profiles(persistent_default(), EMPTY)["items"]["budget.max"]

    assert (item["value"], item["scope"]) == (4_000_000, "PERSISTENT")


def test_clear_masks_persistent_default_with_unknown():
    current = apply(EMPTY, mutation({"op": "CLEAR", "field": "budget.max"}))

    item = merge_profiles(persistent_default(), current)["items"]["budget.max"]

    assert (item["state"], item["value"], item["scope"]) == ("UNKNOWN", None, "CURRENT_SEARCH")


def test_reset_removes_override_and_restores_inheritance():
    current = apply(EMPTY, mutation(set_value("budget.max", 5_000_000)))
    reset = apply(current, mutation({"op": "RESET_TO_DEFAULT", "field": "budget.max"}))

    assert "budget.max" not in reset["items"]
    assert merge_profiles(persistent_default(), reset)["items"]["budget.max"]["value"] == 4_000_000


def test_mark_indifferent_has_its_own_state_without_a_filter_value():
    current = apply(EMPTY, mutation({"op": "MARK_INDIFFERENT", "field": "budget.max"}))

    item = merge_profiles(persistent_default(), current)["items"]["budget.max"]

    assert (item["state"], item["value"], item["strength"]) == ("INDIFFERENT", None, None)


def test_same_stored_state_preserves_original_metadata():
    current = apply(EMPTY, mutation(set_value("budget.max", 4_000_000)))
    repeated = mutation(set_value("budget.max", 4_000_000, evidence_text="4 triệu"))

    assert apply(current, repeated, now=SECOND_UPDATE) == current


def test_explicit_override_equal_to_default_is_a_change():
    current = apply(EMPTY, mutation(set_value("budget.max", 4_000_000)))

    item = merge_profiles(persistent_default(), current)["items"]["budget.max"]

    assert item["scope"] == "CURRENT_SEARCH"


def test_cross_field_validation_rejects_batch_before_changing_original():
    current = apply(EMPTY, mutation(set_value("budget.max", 4_000_000)))
    patch = mutation(set_value("location.area", "Quận 3"), set_value("budget.target", 4_100_000))

    with pytest.raises(ValueError, match="budget.target"):
        apply(current, patch)

    assert list(current["items"]) == ["budget.max"]


def test_current_patch_preserves_existing_unmentioned_fields_and_defaults():
    persistent = persistent_default()
    current = apply(EMPTY, mutation(set_value("location.area", "Quận 3")))
    revised = apply(current, mutation(set_value("budget.target", 3_000_000)))

    assert persistent["items"]["budget.max"]["value"] == 4_000_000
    assert list(current["items"]) == ["location.area"]
    assert revised["items"]["location.area"] == current["items"]["location.area"]


def test_relative_set_uses_inherited_base_and_refuses_a_different_base():
    patch = mutation(
        {"op": "SET", "field": "budget.max", "relative_delta": 500_000, "expected_base": 4_000_000}
    )

    current = apply(EMPTY, patch, base_document=persistent_default())
    assert current["items"]["budget.max"]["value"] == 4_500_000
    with pytest.raises(ValueError, match="base"):
        apply(current, patch, base_document=persistent_default())


def test_date_preserves_original_text_window_precision_and_timezone():
    value = {
        "start": "2027-01-01",
        "end": "2027-01-10",
        "precision": "PART_OF_MONTH",
        "flexible": True,
        "original_text": "đầu tháng sau",
        "timezone": "Asia/Ho_Chi_Minh",
    }

    current = apply(EMPTY, mutation(set_value("move_in_date", value)))

    assert current["items"]["move_in_date"]["value"] == value


def test_unresolved_condition_preserves_text_provenance_and_processing_state():
    original_text = "Chung chủ cũng được nếu giờ giấc tự do"
    patch = mutation(unresolved_notes=[{"text": original_text}])

    current = apply(EMPTY, patch)

    assert current["items"] == {}
    assert current["unresolved_notes"] == [
        {
            "text": original_text,
            "state": "UNRESOLVED",
            "scope": "CURRENT_SEARCH",
            "source": "FORM_EDIT",
            "evidence_ref": "event-1",
            "updated_at": FIRST_UPDATE.isoformat(),
        }
    ]
    assert apply(current, patch, now=SECOND_UPDATE) == current


@pytest.mark.parametrize("levels", [("HARD", "SOFT"), ("SOFT", "HARD")])
def test_one_batch_cannot_assign_two_severities_to_the_same_note(levels):
    with pytest.raises(ValueError, match="conflicting strengths"):
        mutation(unresolved_notes=[{"text": "one clause", "strength": v} for v in levels])


def test_restating_note_with_new_strength_updates_only_its_scope():
    text = "Same conditional preference"
    old = apply(EMPTY, mutation(unresolved_notes=[{"text": text}]))
    patch = mutation(unresolved_notes=[{"text": text, "strength": "SOFT"}])
    softened = apply(old, patch)
    assert len(softened["unresolved_notes"]) == 1
    assert softened["unresolved_notes"][0]["strength"] == "SOFT"
    assert apply(softened, patch, now=SECOND_UPDATE) == softened
    assert apply(softened, mutation(unresolved_notes=[{"text": text}])) == softened
    hardened = apply(
        softened, mutation(unresolved_notes=[{"text": text, "strength": "HARD"}]), now=SECOND_UPDATE
    )
    assert hardened["unresolved_notes"][0]["strength"] == "HARD"
    assert softened["unresolved_notes"][0]["strength"] == "SOFT"


def test_public_catalog_serializes_and_covers_all_twelve_groups():
    definitions = json.loads(json.dumps(catalog()))

    assert {field["group"] for field in definitions} == {
        "property_type",
        "budget",
        "location",
        "occupant_count",
        "move_in_date",
        "commute",
        "floor_area",
        "furnishing_level",
        "amenities",
        "living_rules",
        "lease_duration",
        "priorities",
    }
    assert len({field["key"] for field in definitions}) == len(definitions)


def test_generated_input_schema_exposes_the_same_field_keys_as_the_catalog():
    operation = Mutation.model_json_schema()["$defs"]["Operation"]["properties"]

    assert set(operation["field"]["enum"]) == {field["key"] for field in catalog()}


def test_rejects_an_evidence_quote_containing_only_whitespace():
    with pytest.raises(ValueError, match="blank"):
        mutation(set_value("budget.max", 4_000_000, evidence_text=" \t\n "))


def test_unsorted_and_repeated_property_types_normalize_to_same_selection():
    current = apply(EMPTY, mutation(set_value("property_type", ["STUDIO", "ROOM", "ROOM"])))

    assert current["items"]["property_type"]["value"] == ["ROOM", "STUDIO"]
    assert apply(current, mutation(set_value("property_type", ["ROOM", "STUDIO"]))) == current


@pytest.mark.parametrize("value", [float("inf"), float("nan"), "20.5", True])
def test_rejects_nonfinite_or_coerced_area(value):
    with pytest.raises(ValueError):
        mutation(set_value("floor_area.target", value))


def test_independent_cost_preference_survives_reset_and_cross_scope_target_keeps_basis():
    defaults = apply(
        EMPTY,
        mutation(
            set_value("budget.target", 5_000_000),
            set_value("budget.cost_scope", "TOTAL_COST"),
            scope="PERSISTENT",
        ),
    )
    independent = apply(EMPTY, mutation(set_value("budget.cost_scope", "RENT_ONLY")))
    standalone = apply(independent, mutation(set_value("budget.max", 4_000_000)))
    assert (
        apply(standalone, mutation({"op": "RESET_TO_DEFAULT", "field": "budget.max"}))
        == independent
    )
    local = apply(
        EMPTY,
        mutation(set_value("budget.max", 4_000_000), set_value("budget.cost_scope", "RENT_ONLY")),
        base_document=defaults,
    )
    effective = merge_profiles(defaults, local)["items"]
    assert effective["budget.target"]["cost_scope"] == "TOTAL_COST"
    assert effective["budget.cost_scope"]["value"] == "RENT_ONLY"
    assert "cost_scope" not in defaults["items"]["budget.target"]
