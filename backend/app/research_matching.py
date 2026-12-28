"""Assess each saved criterion against attributed observations, without source I/O."""

from .domain import FIELD_POLICIES, open_conditions, pending_required_condition
from .listing_evidence import CriterionFinding, CriterionGap, Lead, property_family
from .publisher_locality import (
    area_key,
    compare_locality,
    locality_regions,
    region_name,
    split_area,
)
from .rent_evidence import maximum_verdict
from .research_cost import breakdown
from .research_plan import is_ceiling
from .research_runtime import decision_support

_BUDGET_FIELDS = ("budget.max", "budget.target", "budget.cost_scope", "budget.total_max")
_MatchOutcome = tuple[str, str | None, object, str | None, str | None]


def rejects_offer(finding: CriterionGap) -> bool:
    # Match the source query even when mandatory charges are learned only on
    # the detail page. Do not infer a HARD preference from a missing strength.
    return finding.status == "DIFFERS" and (
        finding.strength == "HARD" or is_ceiling(finding.field, finding.strength)
    )


def _normalize_shared_scope(row: Lead, requests: dict) -> Lead:
    # A shared vacancy is a proposal only when the renter accepts that tenure.
    # Recompute on reassessment, including when the preference has been removed.
    if not row.scope_excerpt or (
        row.review_reason != "SHARE" and row.property_type_locator != "description.scope"
    ):
        return row
    shared = "SHARED_ROOM" in requests.get("property_type", {}).get("value", [])
    return row.model_copy(
        update={
            "review_reason": None if shared else "SHARE",
            "published_property_type": "SHARED_ROOM",
            "property_type_locator": "description.scope",
            "unit_scope_pending": True,
        }
    )


def _attach_cost_estimates(row: Lead, requests: dict, occupants: int | None) -> Lead:
    lower = None
    if row.evidence == "MONTHLY_MENTION" and "budget.max" not in row.conflicting_fields:
        lower = row.rent_vnd
        if "budget.total_max" not in row.conflicting_fields:
            lower += row.room_fee_vnd + (occupants or 1) * row.person_fee_vnd
    return row.model_copy(
        update={
            "monthly_min_vnd": lower,
            "cost": breakdown(row, requests, lower) if decision_support() else None,
            "occupants_missing": bool(row.person_fee_vnd and not occupants),
        }
    )


def _classify_match_group(row: Lead, findings: list[CriterionFinding], pending: bool) -> str:
    hard = [f for f in findings if f.strength == "HARD"]
    if row.availability in {"WITHDRAWN", "DISPUTED"} or any(rejects_offer(f) for f in findings):
        return "EXCLUDED"
    if (
        row.review_reason
        or row.unit_scope_pending
        or pending
        or any(f.status != "PASS" for f in hard)
    ):
        return "NEEDS_VERIFICATION"
    return "MATCHES_LISTING" if hard else "SUGGESTION"


def assess_leads(rows, document: dict, area: str | None, *, strict_region=False) -> list[Lead]:
    requests = {
        key: item
        for key, item in document["items"].items()
        if item.get("state") == "KNOWN" and key != "priorities"
    }
    # A form query may supply a location independently of the saved profile.
    if area and all(
        area_key(str(requests.get(key, {}).get("value", ""))) != area_key(area)
        for key in ("location.area", "location.anchor")
    ):
        requests["query.area"] = {"value": area, "strength": None}
    cost_scope = requests.get("budget.cost_scope", {}).get("value")
    occupants = requests.get("occupant_count", {}).get("value")
    pending = pending_required_condition(open_conditions(document))
    ambiguous = {
        key
        for key, val in requests.items()
        if strict_region
        and key in {"location.area", "query.area"}
        and not split_area(val["value"])[1]
        and len(locality_regions(val["value"])) > 1
    }
    assessed = []
    for row in rows:
        row = _attach_cost_estimates(_normalize_shared_scope(row, requests), requests, occupants)
        findings = [
            criterion_finding(row, key, item, item.get("cost_scope", cost_scope))
            for key, item in requests.items()
        ]
        if ambiguous:
            findings = [
                f.model_copy(update={"status": "UNKNOWN"})
                if f.field in ambiguous and f.status == "PASS"
                else f
                for f in findings
            ]
        gaps = [
            CriterionGap(
                **finding.model_dump(exclude={"locator", "excerpt", "status", "option_rank"}),
                status="UNKNOWN" if finding.status == "CONFLICT" else finding.status,
            )
            for finding in findings
            if finding.status != "PASS"
        ]
        group = _classify_match_group(row, findings, pending)
        assessed.append(
            row.model_copy(
                update={"criteria_gaps": gaps, "criteria_findings": findings, "match_group": group}
            )
        )
    return assessed


def _has_field_conflict(row: Lead, key: str, cost_scope: str | None) -> bool:
    if key in row.conflicting_fields:
        return True
    if (
        key in {"budget.max", "budget.target"}
        and cost_scope == "TOTAL_COST"
        and "budget.total_max" in row.conflicting_fields
    ):
        return True
    return key == "budget.total_max" and "budget.max" in row.conflicting_fields


def _conflict_locator(key: str) -> str:
    if key in ("location.area", "query.area"):
        return "published address across listings"
    if key.startswith("budget."):
        return "offers / price"
    if key == "property_type":
        return "published property type across listing observations"
    return "about.floorSize" if key.startswith("floor_area.") else "about.amenityFeature"


def _match_locality(row: Lead, wanted) -> _MatchOutcome:
    status, observed = compare_locality(
        wanted,
        row.published_locality,
        row.published_region,
        row.street_address,
        typed_district=row.published_district,
    )
    local, city = split_area(wanted)
    region = region_name(row.published_region)
    if city and not region:
        status, observed = "UNKNOWN", None
    locator = excerpt = None
    if observed is not None:
        locator = "listing.district + city" if row.published_district else "about.address"
        excerpt = observed
    if (
        status != "DIFFERS"
        and row.published_ward
        and area_key(local) == area_key(row.published_ward)
        and region
        and (not city or region == city)
    ):
        return (
            "PASS",
            None,
            row.published_ward,
            "listing.ward + province",
            row.published_ward,
        )
    return (status, None, observed, locator, excerpt)


def _match_property_type(row: Lead, wanted) -> _MatchOutcome:
    published = row.published_property_type
    if published in wanted:
        status = "PASS"
    elif published is not None and all(property_family(code) != published for code in wanted):
        status = "DIFFERS"
    else:
        status = "UNKNOWN"
    locator = row.property_type_locator
    excerpt = row.scope_excerpt if locator == "title + description.dwelling" else None
    return (status, None, published, locator, excerpt)


def _match_amenity(row: Lead, key: str, wanted: bool) -> _MatchOutcome:
    fact = row.amenity_facts[key]
    observed = fact.matches_positive_preference
    status = "PASS" if observed == wanted else "DIFFERS"
    return (status, None, observed, "about.amenityFeature", f"{fact.name} = {fact.value}")


def _match_floor_area(row: Lead, key: str, wanted) -> _MatchOutcome:
    observed = row.floor_area_m2
    if observed == wanted or (key == "floor_area.min" and observed >= wanted):
        status = "PASS"
    else:
        status = "DIFFERS" if key == "floor_area.min" else "OTHER_VALUE"
    return (status, None, observed, row.area_locator, row.area_excerpt)


def _match_total_cost_budget(row: Lead, key: str, wanted) -> _MatchOutcome:
    if key == "budget.target" and row.cost:
        if row.cost.complete:
            observed = row.cost.high_month_floor
            status = "PASS" if observed == wanted else "OTHER_VALUE"
            return (status, None, observed, row.price_locator, row.fee_coverage_quote)
        return ("UNKNOWN", "TOTAL_COST", None, None, None)
    if key in ("budget.max", "budget.total_max") and row.monthly_min_vnd is not None:
        complete = (
            row.cost.complete
            if row.cost
            else bool(row.fee_coverage_quote and not row.occupants_missing)
        )
        if maximum_verdict(row.monthly_min_vnd, None, wanted) == "FAIL":
            return (
                "DIFFERS",
                None,
                row.monthly_min_vnd,
                row.price_locator,
                row.detail_price_quote,
            )
        if complete:
            observed = row.cost.high_month_floor if row.cost else row.monthly_min_vnd
            return ("PASS", None, observed, row.price_locator, row.fee_coverage_quote)
        return ("UNKNOWN", "TOTAL_COST", None, row.price_locator, row.detail_price_quote)
    return ("UNKNOWN", "TOTAL_COST", None, None, None)


def _match_rent_only_budget(row: Lead, key: str, wanted, peak: int | None) -> _MatchOutcome:
    if (
        row.monthly_peak_vnd
        and not (row.peak_quote or "").strip()
        and (key == "budget.target" or (key == "budget.max" and row.rent_vnd <= wanted))
    ):
        return ("UNKNOWN", "RENT_BASIS", None, None, None)
    if row.evidence != "MONTHLY_MENTION" and row.published_monthly_vnd is not None:
        return ("UNKNOWN", "RENT_BASIS", None, row.price_locator, row.price_quote)
    if row.evidence != "MONTHLY_MENTION":
        return ("UNKNOWN", None, None, None, None)
    observed, locator, excerpt = row.rent_vnd, row.price_locator, row.detail_price_quote
    if (
        key in {"budget.target", "budget.max"}
        and peak
        and peak > observed
        and (row.peak_quote or "").strip()
    ):
        observed, locator, excerpt = peak, "description.payment", row.peak_quote
    if (
        key == "budget.cost_scope"
        or observed == wanted
        or (key == "budget.max" and maximum_verdict(observed, observed, wanted) == "PASS")
    ):
        status = "PASS"
    else:
        status = "DIFFERS" if key == "budget.max" else "OTHER_VALUE"
    return (status, None, observed, locator, excerpt)


def _match_budget(row: Lead, key: str, wanted, cost_scope: str | None) -> _MatchOutcome:
    if key == "budget.total_max":
        cost_scope = "TOTAL_COST"
    peak = (
        row.cost.high_month_floor
        if row.cost and cost_scope == "TOTAL_COST"
        else row.monthly_peak_vnd
    )
    if (
        key in ("budget.max", "budget.total_max")
        and cost_scope in {"RENT_ONLY", "TOTAL_COST"}
        and row.monthly_peak_vnd
        and (row.peak_quote or "").strip()
        and peak is not None
        and peak > wanted
    ):
        return ("DIFFERS", None, peak, "description.payment", row.peak_quote)
    if cost_scope == "TOTAL_COST":
        return _match_total_cost_budget(row, key, wanted)
    if cost_scope != "RENT_ONLY":
        return ("UNKNOWN", "COST_SCOPE", None, None, None)
    return _match_rent_only_budget(row, key, wanted, peak)


def _evaluate_criterion(row: Lead, key: str, wanted, cost_scope: str | None) -> _MatchOutcome:
    if _has_field_conflict(row, key, cost_scope):
        return ("CONFLICT", "CONFLICT", None, _conflict_locator(key), None)
    if key in ("query.area", "location.area"):
        return _match_locality(row, wanted)
    if key == "property_type" and row.property_type_locator:
        return _match_property_type(row, wanted)
    if key in row.amenity_facts and isinstance(wanted, bool):
        return _match_amenity(row, key, wanted)
    if key in ("floor_area.min", "floor_area.target") and row.floor_area_m2 is not None:
        return _match_floor_area(row, key, wanted)
    if key in _BUDGET_FIELDS:
        return _match_budget(row, key, wanted, cost_scope)
    return ("UNKNOWN", None, None, None, None)


def _option_rank(item: dict, wanted, status: str, observed) -> int | None:
    order = item.get("option_order")
    if not (order and isinstance(wanted, list)):
        return None
    if status == "PASS":
        return order.index(observed) + 1 if observed in order else len(order) + 1
    return len(wanted) + 1


def criterion_finding(row: Lead, key: str, item: dict, cost_scope: str | None) -> CriterionFinding:
    wanted = item["value"]
    status, reason, observed, locator, excerpt = _evaluate_criterion(row, key, wanted, cost_scope)
    # A directory can attach one address and size to multiple advertised rooms.
    # Retain exclusions, but withhold a positive verdict until the binding is known.
    if row.unit_scope_pending and status == "PASS":
        status, observed, locator, excerpt = "UNKNOWN", None, None, None
    field = "location.area" if key == "query.area" else key
    return CriterionFinding(
        field=key,
        option_rank=_option_rank(item, wanted, status, observed),
        label="Tổng chi phí tối đa" if key == "budget.total_max" else FIELD_POLICIES[field].label,
        value=wanted,
        strength=item.get("strength"),
        status=status,
        reason=reason,
        observed=observed,
        locator=locator,
        excerpt=excerpt,
    )
