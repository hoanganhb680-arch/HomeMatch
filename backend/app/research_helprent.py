"""Read scoped long-term rentals through HelpRent's public, free API."""

import asyncio
import re
from datetime import UTC, datetime
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel, Field, HttpUrl, StrictInt, ValidationError

from .listing_evidence import (
    Lead,
    PublishedAmenity,
    price_dispute,
    publication_date,
    requested_types,
)
from .publisher_locality import area_key, district_key
from .rent_evidence import monthly_verdict
from .research_reads import PublisherReads

SOURCE = "HelpRent Da Nang"
LISTINGS = "https://helprentdanang.com/api/v1/listings/"
# Scope advertised by this publisher. Other adapters still receive the original area.
CITY_SLUG = "danang"
DETAIL_BUDGET = 7
PROPERTY_TYPES = {"apartment": "APARTMENT", "house": "HOUSE", "villa": "HOUSE"}
TYPE_LABELS = {"apartment": "Căn hộ", "house": "Nhà nguyên căn", "villa": "Biệt thự"}
AMENITIES = {
    "elevator": "amenities.elevator",
    "washing_machine": "amenities.washing_machine",
    "air_conditioner": "amenities.air_conditioning",
}
_cache: dict[tuple, tuple[float, object]] = {}


def covers_city(area: str | None) -> bool:
    return area_key(area or "").replace("-", "") == CITY_SLUG


class PublicCard(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]+$")
    url: HttpUrl
    city: str
    city_slug: Literal["danang"]
    district: str = Field(min_length=1)
    type: Literal["apartment", "house", "villa"]
    term: Literal["long"]
    currency: Literal["VND"]
    price_month: StrictInt = Field(gt=0)
    published_at: str | None = None


class PublicDetail(PublicCard):
    title: str = Field(default="", max_length=300)
    description: str = ""
    area_sqm: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    amenities: list[str] = Field(default_factory=list)


def valid_link(card: PublicCard) -> bool:
    return (
        card.url.scheme == "https"
        and card.url.host == "helprentdanang.com"
        and card.url.port in (None, 443)
        and not (card.url.username or card.url.password or card.url.query or card.url.fragment)
        and card.url.path == f"/{card.city_slug}/rentals/{card.type}/{card.slug}/"
        and covers_city(card.city)
        and district_key(card.district) is not None
    )


async def read_public(reads, kind, url, parse, *, params=None, identity=""):
    # Only normalized public records are retained here. No chat, profile or raw response.
    key = (url, tuple(sorted((params or {}).items())), identity)
    entry = _cache.get(key)
    if entry and entry[0] > monotonic():
        return entry[1]
    response = await reads.request(kind, "GET", url, branch=SOURCE, params=params or {})
    response.raise_for_status()
    value = parse(response.json())
    directive = response.headers.get("cache-control", "").lower()
    age = re.search(r"(?:^|,\s*)max-age=(\d+)", directive)
    if (
        age
        and "public" in directive
        and "no-store" not in directive
        and "no-cache" not in directive
    ):
        _cache[key] = (monotonic() + min(int(age[1]), 300), value)
        if len(_cache) > 128:
            _cache.pop(next(iter(_cache)))
    return value


def cards_from_page(payload: dict) -> tuple[int, list[PublicCard]]:
    rows = payload["results"]
    if not isinstance(rows, list):
        raise TypeError("Invalid HelpRent listing collection")
    cards = []
    for raw in rows:
        try:
            card = PublicCard.model_validate(raw)
        except ValidationError:
            continue
        if valid_link(card):
            cards.append(card)
    if rows and not cards:
        raise ValueError("HelpRent supplied no usable listing fields")
    return len(rows), cards


class CardBatch:
    """Collect observations across pages before using a requested price or district."""

    def __init__(self, issues):
        self.facts = {}
        self.disputed = set()
        self.issues = issues

    def observe(self, cards):
        unique = {}
        for card in cards:
            facts = (str(card.url), district_key(card.district), card.type, card.price_month)
            if self.facts.setdefault(card.slug, facts) != facts:
                self.disputed.add(card.slug)
                self.issues.add("CONFLICTING_CARD")
            unique[card.slug] = card
        return [c for c in unique.values() if c.slug not in self.disputed]


def observation(card: PublicCard, payload: dict, *, structured_only=False) -> Lead | None:
    detail = PublicDetail.model_validate(payload)
    if (
        not valid_link(detail)
        or detail.slug != card.slug
        or detail.url != card.url
        or district_key(detail.district) != district_key(card.district)
    ):
        return None
    verdict = (
        "UNKNOWN"
        if structured_only
        else monthly_verdict(
            f"{detail.title}\n{detail.description}", detail.price_month, structured_monthly=True
        )
    )
    if detail.price_month != card.price_month:
        verdict = "CONFLICT"
    uncertain = verdict != "VERIFIED"
    quote = f"{card.price_month:,} VND/month"
    row = Lead(
        title=detail.title.strip() or f"{TYPE_LABELS[detail.type]} · {detail.district}",
        url=str(detail.url),
        rent_vnd=card.price_month,
        price_quote=quote,
        source=SOURCE,
        publication_id=detail.slug,
        posted_on=publication_date(detail.published_at),
        observed_at=datetime.now(UTC),
        evidence="UNCERTAIN_DETAIL" if uncertain else "MONTHLY_MENTION",
        published_monthly_vnd=card.price_month
        if structured_only and verdict != "CONFLICT"
        else None,
        detail_price_quote=None if uncertain else quote,
        conflicting_fields=["budget.max", "budget.target"] if verdict == "CONFLICT" else [],
        price_locator="HelpRent listing.price_month · currency=VND",
        published_region=detail.city,
        published_district=detail.district,
        published_property_type=PROPERTY_TYPES[detail.type],
        property_type_locator="HelpRent listing.type",
        floor_area_m2=detail.area_sqm,
        area_locator="HelpRent listing.area_sqm",
        amenity_facts={
            field: PublishedAmenity(name=vendor, value=True, matches_positive_preference=True)
            for vendor, field in AMENITIES.items()
            if vendor in detail.amenities
        },
    )
    return row.model_copy(update=price_dispute(card.price_month, detail.price_month))


async def read_helprent(
    reads: PublisherReads,
    ceiling: int | None,
    document: dict,
    *,
    structured_only=False,
    district=None,
    reader=None,
    issues=None,
):
    batch = CardBatch(issues if issues is not None else set())
    types = requested_types(document)
    # Filter only a one-to-one category. "HOUSE" spans houses and villas, and
    # "STUDIO" has no precise equivalent in this API.
    native_type = {"type": "apartment"} if types == ["APARTMENT"] else {}
    params = {"city": CITY_SLUG, "term": "long", "page_size": 10, **native_type}
    if reader:
        return await scoped_offers(reads, params, district, ceiling, reader, batch)
    budget = document["items"].get("budget.target", {})
    target = budget["value"] if budget.get("state") == "KNOWN" else ceiling
    limit = min(target, ceiling) if target is not None and ceiling is not None else target
    count, cards = await read_public(
        reads,
        "discovery",
        LISTINGS,
        cards_from_page,
        params=params | ({"price_max": limit} if limit is not None else {}),
    )

    async def details(card):
        return await read_public(
            reads,
            "detail",
            LISTINGS + card.slug + "/",
            lambda payload: observation(card, payload, structured_only=structured_only),
            identity=("structured:" if structured_only else "") + card.model_dump_json(),
        )

    async def inspect(batch):
        return await asyncio.gather(*(details(card) for card in batch), return_exceptions=True)

    candidates = [c for c in batch.observe(cards) if ceiling is None or c.price_month <= ceiling]
    expand = limit is not None and (ceiling is None or limit < ceiling)
    first = candidates[: 5 if expand else DETAIL_BUDGET]
    results = await inspect(first)
    slots = DETAIL_BUDGET - len(first)
    valid = sum(isinstance(row, Lead) and row.evidence == "MONTHLY_MENTION" for row in results)
    tail = candidates[len(first) :]
    if expand and valid < 5 and slots:
        extra, more = await read_public(
            reads,
            "discovery",
            LISTINGS,
            cards_from_page,
            params=params
            | {"price_min": limit + 1}
            | ({"price_max": ceiling} if ceiling is not None else {}),
        )
        count += extra
        seen = {c.slug for c in first}
        broader = [
            c
            for c in batch.observe(more)
            if c.slug not in seen and (ceiling is None or c.price_month <= ceiling)
        ]
        tail = list({c.slug: c for c in broader + tail}.values())
    tail = [c for c in tail if c.slug not in batch.disputed]
    results.extend(await inspect(tail[:slots]))
    if any(isinstance(r, (ValueError, TypeError, KeyError)) for r in results):
        batch.issues.add("INVALID_DETAIL")
    rows = [
        row for row in results if isinstance(row, Lead) and row.publication_id not in batch.disputed
    ]
    if not rows:
        for result in results:
            if isinstance(result, Exception):
                raise result
    return count, rows


async def scoped_offers(reads, params, district, ceiling, reader, batch):
    """Try the publisher district slug, verify returned geography before detail I/O.
    Raw descriptions stay request-local and never enter the public cache.
    """
    if ceiling is not None:
        params = params | {"price_max": ceiling}
    slug = district_key(district or "")
    filters = [{"district": slug}, {}] if slug else [{}]
    count = 0
    candidates = []
    for query in filters:
        if not reads.remaining["discovery"]:
            break
        try:
            found, cards = await read_public(
                reads, "discovery", LISTINGS, cards_from_page, params=params | query
            )
        except httpx.HTTPStatusError as exc:
            if not query or exc.response.status_code not in {400, 422}:
                raise
            continue
        count += found
        candidates = [
            c
            for c in batch.observe(cards)
            if (not slug or district_key(c.district) == slug)
            and (ceiling is None or c.price_month <= ceiling)
        ]
        if candidates:
            break
    rows = []
    for card in candidates[: min(DETAIL_BUDGET, reads.remaining["detail"])]:
        try:
            response = await reads.request(
                "detail", "GET", LISTINGS + card.slug + "/", branch=SOURCE
            )
            if response.status_code in {404, 410}:
                continue
            response.raise_for_status()
        except httpx.HTTPError:
            # PublisherReads has journaled the failed attempt. Keep sibling
            # observations and let the scheduler mark the batch partial.
            if rows:
                break
            raise
        try:
            payload = response.json()
            row = observation(card, payload, structured_only=True)
        except (ValueError, TypeError, KeyError):
            batch.issues.add("INVALID_DETAIL")
            continue
        if row is None:
            batch.issues.add("INCONSISTENT_DETAIL")
        if row:
            rows.extend(await reader(row, payload.get("description", "")))
    return count, rows
