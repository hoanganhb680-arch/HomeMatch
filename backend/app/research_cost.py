"""One projection for monthly bounds. Unknown charges cannot provide an upper bound."""

from .listing_evidence import CostBreakdown, Lead
from .research_plan import is_ceiling, known_value


def breakdown(row: Lead, items: dict, minimum: int | None) -> CostBreakdown | None:
    if minimum is None or row.unit_scope_pending or row.disputed_monthly_vnd:
        return None
    occupants = known_value(items, "occupant_count")
    conflicts = "budget.total_max" in row.conflicting_fields
    peak = row.monthly_peak_vnd if (row.peak_quote or "").strip() else None
    supported_peak = row.monthly_peak_vnd is None or peak is not None
    high = minimum + max(0, (peak or row.rent_vnd) - row.rent_vnd)
    basis = known_value(items, "budget.cost_scope")
    caps = [
        item["value"]
        for field, item in items.items()
        if item.get("state") == "KNOWN"
        and is_ceiling(field, item.get("strength"))
        and (field == "budget.total_max" or item.get("cost_scope", basis) == "TOTAL_COST")
    ]
    return CostBreakdown(
        occupants=occupants,
        rent_vnd=row.rent_vnd,
        room_fee_vnd=0 if conflicts else row.room_fee_vnd,
        person_fee_vnd=0 if conflicts else row.person_fee_vnd,
        monthly_floor=minimum,
        high_month_floor=high,
        complete=bool(
            (row.fee_coverage_quote or "").strip()
            and supported_peak
            and not conflicts
            and (not row.person_fee_vnd or occupants)
        ),
        headroom_vnd=min(caps) - high if caps else None,
    )
