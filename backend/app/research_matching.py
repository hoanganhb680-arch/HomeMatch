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


def rejects_offer(finding: CriterionGap) -> bool:
    # Match the source query even when mandatory charges are learned only on
    # the detail page. Do not infer a HARD preference from a missing strength.
    return finding.status == "DIFFERS" and (
        finding.strength == "HARD" or is_ceiling(finding.field, finding.strength)
    )


def assess_leads(rows, document: dict, area: str | None, *, strict_region=False) -> list[Lead]:
    requests = {
        key: item
        for key, item in document["items"].items()
        if item.get("state") == "KNOWN" and key != "priorities"
    }
    # A form query may supply a location independently of the saved profile.
    location = area
    if location and all(
        area_key(str(requests.get(key, {}).get("value", ""))) != area_key(location)
        for key in ("location.area", "location.anchor")
    ):
        requests["query.area"] = {"value": location, "strength": None}
    cost_scope = requests.get("budget.cost_scope", {}).get("value")
    occupants = requests.get("occupant_count", {}).get("value")
    pending = pending_required_condition(open_conditions(document))
    ambiguous = {
        k
        for k, v in requests.items()
        if strict_region
        and k in {"location.area", "query.area"}
        and not split_area(v["value"])[1]
        and len(locality_regions(v["value"])) > 1
    }
    assessed = []
    for row in rows:
        # A shared vacancy is a proposal only when the renter accepts that tenure.
        # Recompute on reassessment, including when the preference has been removed.
        if row.scope_excerpt and (
            row.review_reason == "SHARE" or row.property_type_locator == "description.scope"
        ):
            shared = "SHARED_ROOM" in requests.get("property_type", {}).get("value", [])
            row = row.model_copy(
                update={
                    "review_reason": None if shared else "SHARE",
                    "published_property_type": "SHARED_ROOM",
                    "property_type_locator": "description.scope",
                    "unit_scope_pending": True,
                }
            )
        lower = None
        if row.evidence == "MONTHLY_MENTION" and "budget.max" not in row.conflicting_fields:
            lower = row.rent_vnd
            if "budget.total_max" not in row.conflicting_fields:
                lower += row.room_fee_vnd + (occupants or 1) * row.person_fee_vnd
        row = row.model_copy(
            update={
                "monthly_min_vnd": lower,
                "cost": breakdown(row, requests, lower) if decision_support() else None,
                "occupants_missing": bool(row.person_fee_vnd and not occupants),
            }
        )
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
        hard = [f for f in findings if f.strength == "HARD"]
        if row.availability in {"WITHDRAWN", "DISPUTED"} or any(rejects_offer(f) for f in findings):
            group = "EXCLUDED"
        elif (
            row.review_reason
            or row.unit_scope_pending
            or pending
            or any(f.status != "PASS" for f in hard)
        ):
            group = "NEEDS_VERIFICATION"
        elif hard:
            group = "MATCHES_LISTING"
        else:
            group = "SUGGESTION"
        assessed.append(
            row.model_copy(
                update={"criteria_gaps": gaps, "criteria_findings": findings, "match_group": group}
            )
        )
    return assessed


def criterion_finding(row: Lead, key: str, item: dict, cost_scope: str | None) -> CriterionFinding:
    wanted = item["value"]
    status = "UNKNOWN"
    reason = locator = excerpt = observed = None
    if (
        key in row.conflicting_fields
        or (
            key in {"budget.max", "budget.target"}
            and cost_scope == "TOTAL_COST"
            and "budget.total_max" in row.conflicting_fields
        )
        or key == "budget.total_max"
        and "budget.max" in row.conflicting_fields
    ):
        status, reason = "CONFLICT", "CONFLICT"
        if key in ("location.area", "query.area"):
            locator = "published address across listings"
        elif key.startswith("budget."):
            locator = "offers / price"
        elif key == "property_type":
            locator = "published property type across listing observations"
        else:
            locator = "about.floorSize" if key.startswith("floor_area.") else "about.amenityFeature"
    elif key in ("query.area", "location.area"):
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
            status, observed, locator, excerpt = (
                "PASS",
                row.published_ward,
                "listing.ward + province",
                row.published_ward,
            )
    elif key == "property_type" and row.property_type_locator:
        published = row.published_property_type
        if published in wanted:
            status = "PASS"
        elif published is not None and all(property_family(code) != published for code in wanted):
            status = "DIFFERS"
        observed, locator = published, row.property_type_locator
    elif key in row.amenity_facts and isinstance(wanted, bool):
        fact = row.amenity_facts[key]
        observed = fact.matches_positive_preference
        locator, excerpt = "about.amenityFeature", f"{fact.name} = {fact.value}"
        status = "PASS" if observed == wanted else "DIFFERS"
    elif key in ("floor_area.min", "floor_area.target") and row.floor_area_m2 is not None:
        observed, locator, excerpt = row.floor_area_m2, row.area_locator, row.area_excerpt
        if observed == wanted or (key == "floor_area.min" and observed >= wanted):
            status = "PASS"
        else:
            status = "DIFFERS" if key == "floor_area.min" else "OTHER_VALUE"
    elif key in ("budget.max", "budget.target", "budget.cost_scope", "budget.total_max"):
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
            status, observed, locator, excerpt = (
                "DIFFERS",
                peak,
                "description.payment",
                row.peak_quote,
            )
        elif key == "budget.target" and cost_scope == "TOTAL_COST" and row.cost:
            if row.cost.complete:
                observed = row.cost.high_month_floor
                status = "PASS" if observed == wanted else "OTHER_VALUE"
                locator, excerpt = row.price_locator, row.fee_coverage_quote
            else:
                reason = "TOTAL_COST"
        elif (
            cost_scope == "TOTAL_COST"
            and key in ("budget.max", "budget.total_max")
            and row.monthly_min_vnd is not None
        ):
            locator, excerpt = row.price_locator, row.detail_price_quote
            complete = (
                row.cost.complete
                if row.cost
                else bool(row.fee_coverage_quote and not row.occupants_missing)
            )
            if maximum_verdict(row.monthly_min_vnd, None, wanted) == "FAIL":
                status, observed = "DIFFERS", row.monthly_min_vnd
            elif complete:
                status, observed, excerpt = (
                    "PASS",
                    row.cost.high_month_floor if row.cost else row.monthly_min_vnd,
                    row.fee_coverage_quote,
                )
            else:
                reason = "TOTAL_COST"
        elif cost_scope != "RENT_ONLY":
            reason = "TOTAL_COST" if cost_scope == "TOTAL_COST" else "COST_SCOPE"
        elif (
            row.monthly_peak_vnd
            and not (row.peak_quote or "").strip()
            and (key == "budget.target" or key == "budget.max" and row.rent_vnd <= wanted)
        ):
            reason = "RENT_BASIS"
        elif row.evidence != "MONTHLY_MENTION" and row.published_monthly_vnd is not None:
            reason = "RENT_BASIS"
            locator, excerpt = row.price_locator, row.price_quote
        elif row.evidence == "MONTHLY_MENTION":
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
    # A directory can attach one address and size to multiple advertised rooms.
    # Retain exclusions, but withhold a positive verdict until the binding is known.
    if row.unit_scope_pending and status == "PASS":
        status, observed, locator, excerpt = "UNKNOWN", None, None, None
    field = "location.area" if key == "query.area" else key
    rank = None
    order = item.get("option_order")
    if order and isinstance(wanted, list):
        if status == "PASS":
            rank = order.index(observed) + 1 if observed in order else len(order) + 1
        else:
            rank = len(wanted) + 1
    return CriterionFinding(
        field=key,
        option_rank=rank,
        label="Tổng chi phí tối đa" if key == "budget.total_max" else FIELD_POLICIES[field].label,
        value=wanted,
        strength=item.get("strength"),
        status=status,
        reason=reason,
        observed=observed,
        locator=locator,
        excerpt=excerpt,
    )
