"""Price evidence and ordering shared by the rental listing sources."""

import re
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from typing import Literal

from pydantic import Field, JsonValue

from .domain import InputModel, Strength
from .rent_evidence import monthly_verdict, read_rent_table
from .research_geo import Point

HANOI_TIME = timezone(timedelta(hours=7))


class CriterionGap(InputModel):
    field: str
    label: str
    value: JsonValue
    strength: Strength | None
    status: Literal["UNKNOWN", "DIFFERS", "OTHER_VALUE"]
    observed: bool | int | float | str | None = None
    reason: Literal["TOTAL_COST", "COST_SCOPE", "CONFLICT", "RENT_BASIS"] | None = None


class CriterionFinding(CriterionGap):
    option_rank: int | None = None

    status: Literal["PASS", "UNKNOWN", "CONFLICT", "DIFFERS", "OTHER_VALUE"]
    locator: str | None = None
    excerpt: str | None = None


class PublishedAmenity(InputModel):
    name: str
    value: bool
    matches_positive_preference: bool


class PhysicalUnit(InputModel):
    provider: str = Field(min_length=1)
    workspace: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)

    @property
    def key(self):
        return self.provider, self.workspace, self.unit_id


class CostBreakdown(InputModel):
    occupants: int | None
    rent_vnd: int
    room_fee_vnd: int
    person_fee_vnd: int
    monthly_floor: int
    high_month_floor: int
    complete: bool
    headroom_vnd: int | None


class Lead(InputModel):
    cost: CostBreakdown | None = None
    # Local offer identity never asserts a physical unit across publications.
    offer_id: str | None = None
    room_code: str | None = None
    offer_excerpt: str | None = None
    area_excerpt: str | None = None
    range_card: bool = False
    room_fee_vnd: int = Field(default=0, strict=True, ge=0)
    person_fee_vnd: int = Field(default=0, strict=True, ge=0)
    monthly_min_vnd: int | None = None
    monthly_peak_vnd: int | None = Field(default=None, gt=0)
    peak_quote: str | None = Field(default=None, max_length=180)
    fee_coverage_quote: str | None = Field(default=None, max_length=160)
    occupants_missing: bool = False
    review_reason: (
        Literal[
            "AREA",
            "NON_RESIDENTIAL",
            "SHARE",
            "MULTIPLE",
            "RESTRICTION",
            "CONDITIONAL",
            "CARD_DISAGREES",
            "UNVERIFIED",
            "AMBIGUOUS_REGION",
        ]
        | None
    ) = None
    scope_excerpt: str | None = None
    reader_review: bool = False
    unit_scope_pending: bool = False
    suggested_room_fee_vnd: int | None = None
    suggested_person_fee_vnd: int | None = None
    reader_notes: list[dict[str, JsonValue]] = Field(default_factory=list)
    availability: Literal["UNCONFIRMED", "PUBLISHED_VACANT", "WITHDRAWN", "DISPUTED"] = (
        "UNCONFIRMED"
    )
    match_group: (
        Literal["MATCHES_LISTING", "NEEDS_VERIFICATION", "SUGGESTION", "EXCLUDED"] | None
    ) = None

    @property
    def key(self) -> str:
        return self.offer_id or self.url

    physical_unit: PhysicalUnit | None = None
    publication_id: str | None = None
    published_ward: str | None = None
    price_locator: str = "description + price"
    area_locator: str = "about.floorSize + title"
    published_property_type: str | None = None
    property_type_locator: str | None = None
    publication_urls: list[str] = Field(default_factory=list)
    possible_duplicate_urls: list[str] = Field(default_factory=list)
    title: str
    url: str
    price_quote: str
    rent_vnd: int
    source: str
    attribution: str | None = None
    discovered_via: str | None = None
    observed_at: datetime | None = None
    evidence: Literal["CARD_ONLY", "MONTHLY_MENTION", "UNCERTAIN_DETAIL"] = "CARD_ONLY"
    publisher_origin: Literal["Facebook"] | None = None
    # The published period on matching publisher records is not the rental basis.
    published_monthly_vnd: int | None = Field(default=None, gt=0)
    detail_price_quote: str | None = None
    posted_on: date | None = None
    street_address: str | None = None
    published_point: Point | None = None
    published_locality: str | None = None
    published_region: str | None = None
    published_district: str | None = None
    floor_area_m2: float | None = None
    amenity_facts: dict[str, PublishedAmenity] = Field(default_factory=dict)
    criteria_gaps: list[CriterionGap] = Field(default_factory=list)
    criteria_findings: list[CriterionFinding] = Field(default_factory=list)
    disputed_monthly_vnd: list[int] = Field(default_factory=list)
    conflicting_fields: list[str] = Field(default_factory=list)


TITLE_AREA = re.compile(r"(?<![\w.,])([0-9]+(?:[.,][0-9]+)?)\s*m(?:²|2)(?!\w)", re.IGNORECASE)


RENTAL_UNIT_TYPES = ("Accommodation", "Apartment", "Room", "House", "SingleFamilyResidence")

# Exact publisher labels from about.amenityFeature, including the polarity of the feature.
PORTAL_FEATURES = {
    "Điều hòa": ("amenities.air_conditioning", True),
    "WC riêng": ("amenities.private_bathroom", True),
    "Thang máy": ("amenities.elevator", True),
    "Máy giặt": ("amenities.washing_machine", True),
    "Không chung chủ": ("living_rules.owner_shared", False),
}


def published_point(about: dict) -> Point | None:
    geo = about.get("geo")
    if about.get("@type") not in RENTAL_UNIT_TYPES or not isinstance(geo, dict):
        return None
    if geo.get("@type") != "GeoCoordinates" or any(
        isinstance(geo.get(key), bool) for key in ("latitude", "longitude")
    ):
        return None
    try:
        return Point(lat=float(geo["latitude"]), lon=float(geo["longitude"]))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def amenity_observations(about: dict) -> tuple[dict[str, PublishedAmenity], list[str]]:
    features = about.get("amenityFeature")
    if about.get("@type") not in RENTAL_UNIT_TYPES or not isinstance(features, list):
        return {}, []
    facts = {}
    conflicted = set()
    for feature in features:
        if not isinstance(feature, dict) or feature.get("@type") != "LocationFeatureSpecification":
            continue
        name, value = feature.get("name"), feature.get("value")
        if not isinstance(name, str) or name not in PORTAL_FEATURES or not isinstance(value, bool):
            continue
        key, positive = PORTAL_FEATURES[name]
        fact = PublishedAmenity(
            name=name, value=value, matches_positive_preference=value == positive
        )
        if (
            key in facts
            and fact.matches_positive_preference != facts[key].matches_positive_preference
        ):
            conflicted.add(key)
        facts[key] = fact
    return {key: fact for key, fact in facts.items() if key not in conflicted}, sorted(conflicted)


def single_title_area(title: str) -> float | None:
    measurements = list(TITLE_AREA.finditer(title))
    if len(measurements) != 1:
        return None
    match = measurements[0]
    if re.search(r"(?:\d\s*[-–—/+]|[<>≈~≤≥])\s*$", title[: match.start()]) or re.match(
        r"\s*[-–—/+]\s*\d", title[match.end() :]
    ):
        return None
    value = float(match[1].replace(",", "."))
    return value if isfinite(value) and value > 0 else None


def published_floor_area(subject: dict, title: str | None) -> float | None:
    """Require agreement between the advertised unit title and its structured measurement."""
    about = subject.get("about")
    if not isinstance(about, dict) or about.get("@type") not in RENTAL_UNIT_TYPES:
        return None
    size = about.get("floorSize")
    if not isinstance(size, dict) or size.get("unitCode") != "MTK":
        return None
    value = size.get("value")
    if not isinstance(value, (int, float, str)) or isinstance(value, bool):
        return None
    try:
        area = float(value)
        if (
            not isfinite(area)
            or area <= 0
            or any(float(size[key]) != area for key in ("minValue", "maxValue") if key in size)
        ):
            return None
    except (OverflowError, TypeError, ValueError):
        return None
    return area if title is None or single_title_area(title) == area else None


def hard_floor_area(document: dict) -> float | None:
    item = document["items"].get("floor_area.min", {})
    return (
        item["value"] if item.get("state") == "KNOWN" and item.get("strength") == "HARD" else None
    )


def detail_evidence(description: str, rent: int) -> str:
    return (
        "MONTHLY_MENTION"
        if monthly_verdict(description, rent) == "VERIFIED"
        else "UNCERTAIN_DETAIL"
    )


def publication_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    posted = parsed.astimezone(HANOI_TIME).date() if parsed.tzinfo else parsed.date()
    return posted if posted <= datetime.now(HANOI_TIME).date() else None


def price_observation(body: str, rent: int, *, context: tuple[str, ...] = ()) -> dict:
    table = read_rent_table(body)
    verified = table is not None and table.compare(rent) == "VERIFIED"
    if verified and all(
        monthly_verdict(text, rent, structured_monthly=True, allow_heading=True) == "VERIFIED"
        for text in dict.fromkeys(context)
    ):
        excerpt = table.excerpt()
        if excerpt:
            return {"evidence": "MONTHLY_MENTION", "detail_price_quote": excerpt}
    return {"evidence": "UNCERTAIN_DETAIL" if body else "CARD_ONLY", "detail_price_quote": None}


def property_family(kind: str) -> str:
    """A broad category is useful for discovery, never proof of a narrower type."""
    return {"STUDIO": "APARTMENT", "SHARED_ROOM": "ROOM"}.get(kind, kind)


def requested_types(document: dict) -> list[str]:
    item = document["items"].get("property_type", {})
    return item["value"] if item.get("state") == "KNOWN" and item.get("strength") == "HARD" else []


def lead_order(row: Lead) -> tuple:
    return (
        row.evidence != "MONTHLY_MENTION",
        -(row.posted_on or date.min).toordinal(),
        row.rent_vnd,
        row.key,
    )


def price_dispute(card_price: int, detail_price: int) -> dict:
    """Keep both observations, without assuming either came from a fresher publication."""
    if card_price == detail_price:
        return {}
    return {
        "disputed_monthly_vnd": [card_price, detail_price],
        "conflicting_fields": ["budget.max", "budget.target", "budget.total_max"],
        "published_monthly_vnd": None,
        "evidence": "UNCERTAIN_DETAIL",
    }
