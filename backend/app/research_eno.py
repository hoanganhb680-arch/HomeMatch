"""Read Vietnam rental listings through eno.vn's public MCP adapter."""

import asyncio
from datetime import UTC, datetime
from typing import Literal

import httpx
from pydantic import BaseModel, Field, HttpUrl, StrictInt, ValidationError

from .listing_evidence import (
    Lead,
    lead_order,
    price_dispute,
    price_observation,
    property_family,
    publication_date,
)
from .publisher_locality import area_key, compare_locality, district_key, region_key
from .rent_evidence import supports_bounds
from .research_offers import area_evidence

ENO = "https://eno.vn/api/mcp/search"
PROPERTY_TYPES = {
    "room-rental": "ROOM",
    "apartment-rental": "APARTMENT",
    "house-rental": "HOUSE",
}


class EnoRoom(BaseModel):
    id: str | None = None
    title: str = Field(min_length=1)
    url: HttpUrl
    price: StrictInt = Field(gt=0)
    subcategory: Literal["room-rental", "house-rental", "apartment-rental"]
    listing_type: Literal["rent"]
    price_unit: Literal["VND/month", "VND/day"]


async def eno_read(client: httpx.AsyncClient, name: str, arguments: dict):
    response = await client.post(
        ENO,
        headers={"Accept": "application/json, text/event-stream"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    response.raise_for_status()
    return response.json()["result"]["structuredContent"]


def eno_location(record: dict) -> tuple[str, str] | None:
    city, district = record.get("city"), record.get("district")
    if (
        isinstance(city, str)
        and isinstance(district, str)
        and area_key(city)
        and district_key(district)
    ):
        return city, district
    return None


async def eno_detail(
    client: httpx.AsyncClient,
    lead: Lead,
    listing_id: str,
    cards: dict[str, tuple[Lead, tuple[str, str] | None]],
    *,
    documents: list[str] | None = None,
) -> Lead | None:
    raw = (await eno_read(client, "get_listing_details", {"id": listing_id}))["listing"]
    if not isinstance(raw, dict) or raw.get("id") != listing_id:
        raise ValueError("Inconsistent listing identity")
    card = cards.get(raw.get("url"))
    if card is None:
        raise ValueError("Inconsistent listing identity")
    lead, card_location = card
    if raw.get("status") != "active":
        if not isinstance(raw.get("status"), str) or not raw["status"]:
            raise ValueError("Missing listing status")
        return None
    detail = EnoRoom.model_validate(raw)
    if detail.price_unit != "VND/month":
        raise ValueError("Inconsistent rental period")
    location = eno_location(raw)
    same_location = bool(
        location
        and card_location
        and region_key(location[0]) == region_key(card_location[0])
        and district_key(location[1]) == district_key(card_location[1])
    )
    same_type = PROPERTY_TYPES[detail.subcategory] == lead.published_property_type
    observation = {"evidence": "UNCERTAIN_DETAIL"}
    if same_location:
        observation.update(published_region=location[0], published_district=location[1])
    if same_type:
        observation["property_type_locator"] = "eno listing.subcategory"
    else:
        observation.update(published_property_type=None, conflicting_fields=["property_type"])
    if dispute := price_dispute(lead.rent_vnd, detail.price):
        dispute["conflicting_fields"].extend(observation.get("conflicting_fields", ()))
        observation.update(dispute)
    if (
        same_type
        and (same_location or (not location and not card_location))
        and detail.price == lead.rent_vnd
    ):
        body = raw.get("description")
        if documents is not None:
            if isinstance(body, str):
                documents.append(body)
                if detail.title != lead.title:
                    documents.append(detail.title)
            return lead.model_copy(
                update={
                    **observation,
                    "observed_at": datetime.now(UTC),
                    "posted_on": publication_date(raw.get("posted_at")) or lead.posted_on,
                    "published_monthly_vnd": detail.price,
                    "price_locator": "eno card + detail.price / price_unit",
                }
            )
        observation.update(
            price_observation(
                body if isinstance(body, str) else "",
                detail.price,
                context=(lead.title, detail.title),
            )
        )
        if isinstance(body, str):
            observation.update(area_evidence(body, detail.title))
        observation["price_locator"] = "eno card + detail.price / price_unit + description"
        if observation["evidence"] != "MONTHLY_MENTION":
            observation["price_locator"] = "eno card + detail.price / price_unit"
            observation["published_monthly_vnd"] = detail.price
    return lead.model_copy(
        update={
            **observation,
            "observed_at": datetime.now(UTC),
            "posted_on": publication_date(raw.get("posted_at")),
        }
    )


async def _optional_detail(client, card, key, aliases):
    """Legacy batch reads can still return an unverified card on detail failure."""
    try:
        return await eno_detail(client, card, key, aliases)
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return card


class PublicationIndex:
    """Remember disagreements across filters, pages and checkpoint replays."""

    def __init__(self):
        self.facts = {}
        self.owners = {}
        self.conflicts = set()

    @staticmethod
    def key(uid, url):
        return ("id", uid) if uid else ("url", url)

    def observe(self, records):
        for uid, url, price, kind, city, district in records:
            key = self.key(uid, url)
            facts = (price, kind, city, district)
            previous = self.owners.setdefault(url, key)
            if previous != key:
                self.conflicts.update((previous, key))
            if self.facts.setdefault(key, facts) != facts:
                self.conflicts.add(key)

    def disputed(self, uid, url):
        return self.key(uid, url) in self.conflicts


def native_category(property_types: list[str] | None) -> str | None:
    """Only narrow discovery if one source category can cover the request."""
    if not property_types or len(property_types) != 1:
        return None
    broad_kind = property_family(property_types[0])
    return next((key for key, code in PROPERTY_TYPES.items() if code == broad_kind), None)


async def read_eno(
    client: httpx.AsyncClient,
    ceiling: int | None,
    area: str = "",
    *,
    detail_limit: int = 5,
    card_locations: dict | None = None,
    property_types: list[str] | None = None,
    scoped_city: str | None = None,
    hard_area: str | None = None,
    offset: int = 0,
    text_search: bool = False,
    pagination: dict | None = None,
    structured_only: bool = False,
):
    filters = {
        "category": "rentals",
        "type": "rent",
        **({"price_max": ceiling} if ceiling is not None else {}),
        "limit": 20,
    }
    if category := native_category(property_types):
        filters["subcategory"] = category
    # eno's location filter accepts city and district names. Full-text search also
    # covers landmarks that do not have their own entry in the location filter.
    location_filter = {("q" if text_search else "province"): area} if area else {}
    if offset:
        filters["offset"] = offset
    page = await eno_read(client, "search_listings", filters | location_filter)
    if area and not scoped_city and not offset and page["listings"] == []:
        page = await eno_read(client, "search_listings", filters | {"q": area})
        if pagination is not None:
            pagination["text_search"] = True
    listings = page["listings"]
    if pagination is not None:
        pagination.update(next_offset=page.get("next_offset"), capped=page.get("capped") is True)
    if not isinstance(listings, list):
        raise TypeError("Invalid eno.vn listing collection")
    cards = {}
    parsed = []
    records = []
    for raw in listings:
        # "rentals" includes non-housing inventory. Apply the supported
        # publication types before validating residential price and period.
        category = raw.get("subcategory") if isinstance(raw, dict) else None
        if isinstance(category, str) and category.strip() and category not in PROPERTY_TYPES:
            continue
        try:
            row = EnoRoom.model_validate(raw)
        except ValidationError:
            if pagination is not None:
                pagination["invalid_card"] = True
            continue
        location = eno_location(raw)
        # A daily listing is outside the monthly reader. Still retain the period
        # in the identity check so that a contradictory duplicate cannot pass.
        if row.price_unit == "VND/month":
            parsed.append((raw, row, location))
        records.append(
            (
                row.id,
                str(row.url),
                row.price,
                row.subcategory
                if row.price_unit == "VND/month"
                else (row.subcategory + ":" + row.price_unit),
                region_key(location[0]) if location else None,
                district_key(location[1]) if location else None,
            )
        )
    index = PublicationIndex()
    index.observe(records)
    if pagination is not None:
        pagination["observations"] = records
    for raw, row, location in parsed:
        if index.disputed(row.id, str(row.url)):
            continue
        if scoped_city and (not location or region_key(location[0]) != region_key(scoped_city)):
            continue
        if (
            location
            and hard_area
            and compare_locality(hard_area, None, location[0], None, typed_district=location[1])[0]
            == "DIFFERS"
        ):
            continue
        url = str(row.url)
        if not url.startswith("https://eno.vn/listings/") or (
            ceiling is not None and row.price > ceiling
        ):
            continue
        quote = f"{row.price} VND/month"
        if structured_only or supports_bounds(f"{row.title}. {quote}", quote, row.price, row.price):
            lead = Lead(
                title=row.title,
                url=url,
                price_quote=quote,
                rent_vnd=row.price,
                source="eno.vn",
                publication_id=row.id,
                posted_on=publication_date(raw.get("posted_at")),
                published_property_type=PROPERTY_TYPES[row.subcategory],
            )
            cards[url] = (lead, row.id, location)
            if card_locations is not None and location:
                card_locations[url] = location

    # The detail service identifies an eno publication by ID. A card without an ID
    # has only its own URL as evidence of identity.
    by_id = {}
    leads = {}
    for url, (card, listing_id, location) in cards.items():
        key = ("id", listing_id) if listing_id else ("url", url)
        if key not in leads or lead_order(card) < lead_order(leads[key]):
            leads[key] = card
        if listing_id:
            by_id.setdefault(listing_id, {})[url] = (card, location)
    candidates = sorted(by_id, key=lambda key: lead_order(leads[("id", key)]))[:detail_limit]
    details = await asyncio.gather(
        *(_optional_detail(client, leads[("id", key)], key, by_id[key]) for key in candidates)
    )
    for key, detail in zip(candidates, details, strict=True):
        leads[("id", key)] = detail
    return len(listings), [
        lead
        for lead in leads.values()
        if lead is not None
        and (
            not scoped_city
            or detail_limit == 0
            or region_key(lead.published_region) == region_key(scoped_city)
        )
    ]
