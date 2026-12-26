"""Keep publication aliases, physical units and ambiguous co-locations separate."""

from collections import defaultdict
from collections.abc import Iterable
from unicodedata import normalize
from urllib.parse import urldefrag

from .listing_evidence import Lead


def location_conflicts(editions: list[Lead]) -> bool:
    # Compare each published level independently. Missing evidence is not a disagreement.
    for field in ("published_region", "published_district", "published_locality", "published_ward"):
        values = {
            " ".join(normalize("NFC", name).casefold().split())
            for row in editions
            if (name := getattr(row, field)) and name.strip()
        }
        if len(values) > 1:
            return True
    return False


def consolidate(rows: Iterable[Lead]) -> list[Lead]:
    groups = defaultdict(list)
    neighbours = defaultdict(list)
    for row in rows:
        publication = (row.source, row.publication_id or urldefrag(row.url).url, row.room_code)
        key = (
            ("unit", *row.physical_unit.key) if row.physical_unit else ("publication", *publication)
        )
        groups[key].append(row)
    results = []
    for key, editions in groups.items():
        row = max(
            editions,
            key=lambda r: (
                r.observed_at.timestamp() if r.observed_at else 0,
                r.evidence == "MONTHLY_MENTION",
                bool((r.fee_coverage_quote or "").strip()),
                r.url,
            ),
        )
        availability = {r.availability for r in editions} - {"UNCONFIRMED"}
        urls = sorted({urldefrag(r.url).url for r in editions})
        conflicting = set().union(*(r.conflicting_fields for r in editions))
        changes = {}
        if availability & {"WITHDRAWN", "DISPUTED"}:
            changes["availability"] = "WITHDRAWN" if availability == {"WITHDRAWN"} else "DISPUTED"
        # A stable unit ID identifies the dwelling, not the contract on offer.
        # A contradictory scope cannot be cleared by choosing the newest URL.
        scopes = {r.review_reason for r in editions}
        if len(scopes) > 1 and scopes - {None, "UNVERIFIED", "AMBIGUOUS_REGION"}:
            changes.update(
                unit_scope_pending=True,
                review_reason="UNVERIFIED",
                scope_excerpt=None,
                fee_coverage_quote=None,
            )
        # A point estimate is not a stable entrance when publications disagree.
        if (
            len(
                {
                    (r.published_point.lat, r.published_point.lon)
                    for r in editions
                    if r.published_point
                }
            )
            > 1
        ):
            changes["published_point"] = None
        # Compare the whole rent schedule. Never let the latest teaser price erase
        # an earlier higher recurring rent, or carry its citation to another ad.
        if len({r.monthly_peak_vnd for r in editions}) > 1:
            conflicting.update(("budget.max", "budget.target", "budget.total_max"))
            changes.update(monthly_peak_vnd=None, peak_quote=None, fee_coverage_quote=None)
        if len({(r.room_fee_vnd, r.person_fee_vnd) for r in editions}) > 1:
            conflicting.add("budget.total_max")
            changes.update(
                room_fee_vnd=0, person_fee_vnd=0, offer_excerpt=None, fee_coverage_quote=None
            )
        if len({r.published_property_type for r in editions if r.property_type_locator}) > 1:
            conflicting.add("property_type")
            changes.update(published_property_type=None, property_type_locator=None)
        # Selecting a representative must never erase a dispute seen on a sibling.
        observed_prices = {p for r in editions for p in (r.rent_vnd, *r.disputed_monthly_vnd)}
        if len(observed_prices) > 1:
            changes["disputed_monthly_vnd"] = sorted(observed_prices)
            conflicting.update(("budget.max", "budget.target", "budget.cost_scope"))
            changes.update(
                evidence="UNCERTAIN_DETAIL",
                detail_price_quote=None,
                published_monthly_vnd=None,
                fee_coverage_quote=None,
            )
        if len({r.floor_area_m2 for r in editions if r.floor_area_m2 is not None}) > 1:
            conflicting.update(("floor_area.min", "floor_area.target"))
            changes["floor_area_m2"] = None
        for field in set().union(*(r.amenity_facts for r in editions)):
            if (
                len(
                    {
                        r.amenity_facts[field].matches_positive_preference
                        for r in editions
                        if field in r.amenity_facts
                    }
                )
                > 1
            ):
                conflicting.add(field)
        if location_conflicts(editions):
            conflicting.update(("location.area", "query.area"))
        result = row.model_copy(
            update=dict(changes, publication_urls=urls, conflicting_fields=sorted(conflicting))
        )
        results.append(result)
        if row.street_address:
            address = " ".join(row.street_address.casefold().split())
            neighbours[(row.published_region, row.published_locality, address)].append(result)
    links = {}
    for nearby in neighbours.values():
        for row in nearby:
            links[row.url] = [
                other.url
                for other in nearby
                if other.url != row.url
                and (
                    not row.physical_unit
                    or not other.physical_unit
                    or row.physical_unit.key[:2] != other.physical_unit.key[:2]
                )
            ][:5]
    return [r.model_copy(update={"possible_duplicate_urls": links.get(r.url, [])}) for r in results]
