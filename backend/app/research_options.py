"""Propose minimal, observed, run-only changes. Re-evaluate against every HARD condition."""

from collections import Counter
from math import isfinite

from .domain import FIELD_POLICIES, budget_basis
from .listing_evidence import Lead
from .publisher_locality import region_name, registered_district, split_area
from .research_matching import assess_leads, rejects_offer
from .research_plan import known_value

NUMERIC_LIMITS = {"budget.max", "budget.total_max", "floor_area.min"}


def _relax(field, item, value):
    policy = FIELD_POLICIES.get("budget.max" if field == "budget.total_max" else field)
    if policy is None:
        raise ValueError("unknown trial field")
    prior = item["value"]
    if field in NUMERIC_LIMITS:
        if type(value) not in (int, float) or (type(value) is float and not isfinite(value)):
            raise ValueError("invalid numeric limit")
        if policy.kind == "integer" and type(value) is not int:
            raise ValueError("non-integral currency")
        if not policy.minimum <= value <= policy.maximum:
            raise ValueError("outside catalog bounds")
        if not (value < prior if field == "floor_area.min" else value > prior):
            raise ValueError("not a relaxation")
    elif field == "property_type":
        # Sharing changes the tenancy, not just the category of the dwelling.
        extra = value if isinstance(value, list) else [value]
        if (
            not extra
            or any(v not in policy.options or v == "SHARED_ROOM" or v in prior for v in extra)
            or len(set(extra)) != len(extra)
        ):
            raise ValueError("invalid additional type")
        value = [*prior, *extra]
    elif field == "location.area" and isinstance(value, str):
        local, city = split_area(prior)
        district, new_city = split_area(value)
        if not local or not city or city != new_city or not registered_district(district, city):
            raise ValueError("unverified alternative district")
    elif policy.kind == "boolean" and value is None:
        return {**item, "strength": "SOFT"}
    else:
        raise ValueError("unsupported relaxation")
    return {**item, "value": value}


def apply_trial(document: dict, changes: dict) -> dict:
    items = dict(document["items"])
    for field, value in changes.items():
        if known_value(items, field) is None or items[field].get("strength") == "SOFT":
            raise ValueError("not a known limit")
        items[field] = _relax(field, items[field], value)
    return {**document, "items": items}


def compose_trial(document: dict, previous: dict, changes: dict) -> dict:
    """Validate this step against the selected snapshot before flattening a chain."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("empty trial")
    apply_trial(document, changes)
    merged = previous | changes
    if "property_type" in previous and "property_type" in changes:

        def additions(value):
            return value if isinstance(value, list) else [value]

        merged["property_type"] = additions(previous["property_type"]) + additions(
            changes["property_type"]
        )
    return merged


def required_changes(row: Lead, document: dict):
    if (
        row.review_reason
        or row.unit_scope_pending
        or row.conflicting_fields
        or row.availability in {"WITHDRAWN", "DISPUTED"}
        or not row.observed_at
        or row.disputed_monthly_vnd
        or row.evidence != "MONTHLY_MENTION"
    ):
        return None
    changes = {}
    for finding in row.criteria_findings:
        if not rejects_offer(finding):
            if finding.strength == "HARD" and finding.status != "PASS":
                return None
            continue
        key, value = finding.field, finding.observed
        if key in {"budget.max", "budget.total_max"}:
            basis = (
                "TOTAL_COST" if key == "budget.total_max" else budget_basis(document["items"], key)
            )
            if basis not in {"TOTAL_COST", "RENT_ONLY"}:
                return None
            if basis == "TOTAL_COST" and not (row.cost and row.cost.complete):
                return None
        elif key == "location.area":
            city = region_name(row.published_region)
            if not registered_district(row.published_district, city):
                return None
            value = f"{row.published_district}, {city}"
        elif type(value) is bool and key in row.amenity_facts:
            value = None
        elif key not in NUMERIC_LIMITS and key != "property_type":
            return None
        changes[key] = value
    return changes or None


def options(rows, document, area):
    """Find the smallest observed edits, retaining distinct trade-offs on different axes."""
    pool, points = [], set()
    for row in rows:
        if row.match_group != "EXCLUDED":
            continue
        change = required_changes(row, document)
        if change:
            points.add(tuple(sorted(change.items())))
            pool.append(row)
    items = document["items"]
    priority = known_value(items, "priorities") or {}
    order, weights = priority.get("order", []), priority.get("weights", {})
    best = {}
    for point in sorted(points):
        change = dict(point)
        try:
            trial = apply_trial(document, change)
        except ValueError:
            continue
        checked = assess_leads(pool, trial, change.get("location.area", area), strict_region=True)
        added = [r for r in checked if r.match_group == "MATCHES_LISTING"]
        if not added:
            continue
        units = {r.physical_unit.key for r in added if r.physical_unit}
        offers = {r.key for r in added if not r.physical_unit}
        # Categorical choices are incomparable. Numeric distances are compared
        # only inside the same set of dimensions, never VND against square metres.
        axes = tuple((k, None if k in NUMERIC_LIMITS else v) for k, v in point)
        delta = tuple(abs(v - items[k]["value"]) for k, v in point if k in NUMERIC_LIMITS)
        alt = {
            "changes": change,
            "units": len(units),
            "offers": len(offers),
            "example": min(r.url for r in added),
        }
        # Keep incomparable trade-offs, e.g. smaller rent increase versus less lost area.
        # Sorted points alone would arbitrarily privilege the first field.
        choices = best.setdefault(axes, [])
        if any(all(a <= b for a, b in zip(other, delta, strict=True)) for other, _ in choices):
            continue
        choices[:] = [
            (other, old)
            for other, old in choices
            if not all(a <= b for a, b in zip(delta, other, strict=True))
        ]
        choices.append((delta, alt))

    def rank(option):
        fields = option["changes"]
        affected = {*fields, *(k.split(".")[0] for k in fields)}
        penalty = tuple(k in affected for k in order)
        weight = sum(weights.get(k, weights.get(k.split(".")[0], 1)) for k in fields)
        return len(fields), penalty, weight, -option["units"], -option["offers"]

    ranked = sorted((alt for frontier in best.values() for _, alt in frontier), key=rank)
    return [alt for alt in ranked if len(alt["changes"]) == len(ranked[0]["changes"])]


def diagnose(rows, report, document, area, events):
    failed = any(e.get("status") != "OK" for e in events)
    incomplete = report.get("incomplete", False) or failed
    missing = Counter(
        f.field
        for r in rows
        if r.match_group == "NEEDS_VERIFICATION"
        for f in r.criteria_findings
        if f.strength == "HARD" and f.status != "PASS"
    )
    excluded = Counter(
        f.field
        for r in rows
        if r.availability not in {"WITHDRAWN", "DISPUTED"}
        for f in r.criteria_findings
        if rejects_offer(f)
    )
    # A capped crawl can still prove the existence of individual alternatives.
    # Never treat provider or reader failures as evidence that demand is too strict.
    capped = (
        report.get("stop_reason") == "BUDGET_EXHAUSTED"
        and bool(report.get("sources"))
        and all(s.get("status") in {"OK", "EMPTY"} for s in report["sources"])
    )
    enough = report["summary"]["matched"] > 0
    cause = (
        "MATCHES"
        if enough
        else "PARTIAL"
        if incomplete
        else "VERIFY"
        if missing
        else "LIMITS"
        if excluded
        else "COVERAGE"
    )
    return {
        "reason": cause,
        "cost_scope": budget_basis(document["items"], "budget.max"),
        "labels": {
            f.field: f.label
            for r in rows
            for f in r.criteria_findings
            if f.field in missing or f.field in excluded or f.strength == "SOFT"
        },
        "missing": dict(missing),
        "violations": dict(excluded),
        "observations": len(rows),
        "limited": incomplete,
        "withdrawn": sum(r.availability in {"WITHDRAWN", "DISPUTED"} for r in rows),
        "alternatives": options(rows, document, area)
        if not enough and excluded and not failed and (not incomplete or capped)
        else [],
    }
