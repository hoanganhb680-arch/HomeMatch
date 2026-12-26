"""Shared shortlist ordering, independent of discovery and provider calls."""

from collections import deque
from itertools import groupby
from urllib.parse import urlsplit

from .listing_evidence import CriterionGap, Lead, lead_order
from .publisher_locality import area_key, region_key
from .research_matching import rejects_offer
from .research_runtime import decision_ranking


def portal_district(row: Lead) -> str:
    # Directory coverage and v10 replay only, never evidence of location.
    path = urlsplit(row.url).path.split("/")
    return path[2] if row.source == "Trọ Hà Nội" and len(path) >= 4 else ""


def locality_bucket(row: Lead) -> tuple[str, str]:
    """Use only attributed geography. URL structure is publisher-specific."""
    if not decision_ranking():
        return "", portal_district(row)
    if "location.area" in row.conflicting_fields:
        return "", ""
    locality = row.published_district or row.published_ward or row.published_locality
    # A directory can diversify reads for unlocated cards, never prove a match.
    return region_key(row.published_region), area_key(locality or portal_district(row))


def across_districts(rows: list[Lead]) -> list[Lead]:
    groups: dict[tuple[str, str], deque] = {}
    for row in rows:
        groups.setdefault(locality_bucket(row), deque()).append(row)
    queue = deque(groups.values())
    result = []
    while queue:
        group = queue.popleft()
        result.append(group.popleft())
        if group:
            queue.append(group)
    return result


def soft_penalty(gap: CriterionGap) -> float:
    if gap.status == "OTHER_VALUE" and gap.field in {"budget.target", "floor_area.target"}:
        return min(1.0, abs(gap.observed - gap.value) / gap.value)
    return 1.0


def provisional_rent(row: Lead) -> bool:
    """An in-range published amount may support a lead, never a HARD pass.

    Require a verified dwelling scope and preserve the price-basis gap. This
    fallback cannot substitute for evidence of a requested location or amenity.
    """
    return bool(
        row.observed_at
        and row.scope_excerpt
        and not row.unit_scope_pending
        and not row.review_reason
        and not row.conflicting_fields
        and row.published_monthly_vnd == row.rent_vnd
        and row.match_group == "NEEDS_VERIFICATION"
        and row.criteria_findings
        and all(
            f.field == "budget.max"
            and f.status == "UNKNOWN"
            and f.reason == "RENT_BASIS"
            and row.rent_vnd <= f.value
            for f in row.criteria_findings
        )
    )


def shortlists(
    rows,
    *,
    citywide: bool,
    min_m2: float | None,
    priorities: dict | None = None,
    anchor_city: str | None = None,
):
    priorities = priorities or {}
    order = priorities.get("order", [])
    weights = priorities.get("weights", {})

    enhanced = decision_ranking()

    def penalties(row, optimistic=False):
        soft = {
            g.field: soft_penalty(g)
            for g in row.criteria_gaps
            if g.strength == "SOFT" and not (optimistic and g.status == "UNKNOWN")
        }
        # Membership is assessed independently. Even HARD alternatives can
        # have a soft internal order. Equal/unranked fields add no penalty.
        for finding in row.criteria_findings:
            if finding.option_rank is not None and not (
                optimistic and finding.status in {"UNKNOWN", "CONFLICT"}
            ):
                soft[finding.field] = (finding.option_rank - 1) / len(finding.value)
        # An explicit order is ordinal. A group takes its least satisfied field once,
        # and an exact field weight overrides a weight on its group.
        ordered_penalties = tuple(
            max((v for k, v in soft.items() if k == key or k.split(".")[0] == key), default=0)
            for key in order
        )
        weighted = {}
        for field, penalty in soft.items():
            group = field.split(".")[0]
            key = group if field not in weights and group in weights else field
            weighted[key] = max(weighted.get(key, 0), penalty * weights.get(key, 1))
        return ordered_penalties, sum(weighted.values())

    def evidence_tier(row):
        # Compare pessimistic penalties first. Break a tie by the achievable
        # bound without inventing a probability or counting the same group twice.
        return (
            enhanced and row.match_group != "MATCHES_LISTING",
            sum(g.strength == "HARD" for g in row.criteria_gaps),
            min_m2 is not None and row.floor_area_m2 is None,
            row.evidence != "MONTHLY_MENTION",
            penalties(row),
            penalties(row, optimistic=True) if enhanced else (),
            sum(g.strength is None for g in row.criteria_gaps),
        )

    def rank(row):
        base = lead_order(row)
        if not enhanced:
            return evidence_tier(row), base
        # Slot and publication IDs can change across pages. Bind exact ties
        # to the stable provider/workspace/unit when one is available.
        identity = row.physical_unit.key if row.physical_unit else (row.source, row.url, row.key)
        return evidence_tier(row), (*base[:-1], identity)

    ordered = sorted(
        (
            row
            for row in rows
            if row.match_group != "EXCLUDED"
            and not row.disputed_monthly_vnd
            and (min_m2 is None or row.floor_area_m2 is None or row.floor_area_m2 >= min_m2)
            and not any(rejects_offer(g) for g in row.criteria_gaps)
        ),
        key=rank,
    )
    candidates = [
        row
        for row in ordered
        if row.evidence == "MONTHLY_MENTION"
        or provisional_rent(row)
        or (row.unit_scope_pending and row.observed_at and row.published_monthly_vnd)
        # A scoped city is enough for a lead, never for a proximity PASS.
        or (
            anchor_city
            and row.observed_at
            and row.published_monthly_vnd
            and row.published_region
            and region_key(row.published_region) == region_key(anchor_city)
            and row.match_group == "NEEDS_VERIFICATION"
        )
        or (
            row.observed_at
            and any(
                f.status == "PASS"
                or (
                    f.field in {"location.area", "query.area"}
                    and f.status == "UNKNOWN"
                    and f.locator
                    and f.observed is not None
                    and row.published_monthly_vnd
                )
                for f in row.criteria_findings
            )
        )
    ]
    if citywide:
        candidates = [
            row
            for _, group in groupby(candidates, evidence_tier)
            for row in across_districts(list(group))
        ]
    top = candidates[:5]
    promoted = {row.key for row in top if row.evidence != "MONTHLY_MENTION"}
    uncertain = [
        row for row in ordered if row.evidence != "MONTHLY_MENTION" and row.key not in promoted
    ]
    return top, uncertain[:5]
