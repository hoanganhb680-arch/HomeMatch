"""Read only the public inventory of a single owner-authorized GiayToNha workspace."""

import os
from datetime import UTC, datetime
from math import isfinite
from urllib.parse import urlsplit
from uuid import UUID

from .listing_evidence import Lead, PhysicalUnit

ROOT = "https://api.giaytonha.com/public/v1/listings"


def feed_settings():
    key = os.getenv("GIAYTONHA_API_KEY")
    workspace = os.getenv("F02_INVENTORY_WORKSPACE")
    template = os.getenv("F02_INVENTORY_PUBLIC_URL", "")
    parsed = urlsplit(template)
    if (
        key
        and workspace
        and parsed.scheme == "https"
        and parsed.hostname
        and not parsed.username
        and "{listing_id}" in parsed.path
    ):
        return key, workspace, template
    return None


async def feed_page(reads, area, page):
    key, _, _ = feed_settings()
    response = await reads.request(
        "discovery",
        "GET",
        ROOT,
        headers={"Authorization": f"Bearer {key}"},
        params={
            "searchText": area,
            "assetType": "BUILDING",
            "page": page,
            "perPage": 12,
        },
    )
    response.raise_for_status()
    data = response.json()
    return [str(UUID(row["id"])) for row in data["data"]], page * 12 < data["total"]


async def feed_units(reads, listing_id):
    key, workspace, template = feed_settings()
    listing_id = str(UUID(listing_id))
    response = await reads.request(
        "detail", "GET", ROOT + "/" + listing_id, headers={"Authorization": f"Bearer {key}"}
    )
    response.raise_for_status()
    return inventory_rows(response.json(), workspace, template, listing_id)


def consistent_units(units):
    """Resolve repeats before filtering. A later vacant copy cannot erase a contrary record."""
    by_id = {}
    disputed = set()
    for unit in units:
        if not isinstance(unit, dict):
            continue
        try:
            key = str(UUID(unit["id"]))
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        first = by_id.setdefault(key, unit)
        if any(
            first.get(field) != unit.get(field)
            or isinstance(first.get(field), bool) != isinstance(unit.get(field), bool)
            for field in ("availability", "billingCycle", "rentPrice", "area", "name")
        ):
            disputed.add(key)
    for key, unit in by_id.items():
        if key not in disputed:
            yield key, unit


def inventory_rows(data, workspace, template, listing_id):
    if data.get("id") != listing_id:
        return []
    found = []
    for unit_id, unit in consistent_units(data.get("units") or []):
        price = unit.get("rentPrice")
        if (
            unit.get("availability") != "VACANT"
            or unit.get("billingCycle") != "MONTH"
            or type(price) not in (float, int)
            or not isfinite(price)
            or price != int(price)
            or price <= 0
        ):
            continue
        url = template.replace("{listing_id}", listing_id).replace("{unit_id}", unit_id)
        if "{unit_id}" not in template:
            url = url.split("#")[0] + "#unit-" + unit_id
        size = unit.get("area")
        found.append(
            Lead(
                physical_unit=PhysicalUnit(
                    provider="GiayToNha", workspace=workspace, unit_id=unit_id
                ),
                publication_id=listing_id,
                availability="PUBLISHED_VACANT",
                title=" · ".join(filter(None, (data.get("name"), unit.get("name")))) or unit_id,
                url=url,
                source="GiayToNha",
                price_quote=f"{int(price)} VND/month",
                rent_vnd=int(price),
                evidence="MONTHLY_MENTION",
                detail_price_quote=f"{int(price)} VND/month",
                price_locator="units[].rentPrice + billingCycle",
                area_locator="units[].area",
                observed_at=datetime.now(UTC),
                published_region=data.get("province"),
                published_ward=data.get("ward"),
                street_address=data.get("address"),
                floor_area_m2=size
                if type(size) in (float, int) and isfinite(size) and size > 0
                else None,
            )
        )
    return found
