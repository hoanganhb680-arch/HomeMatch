"""Price evidence and ordering shared by the Hanoi listing sources."""

import re
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from typing import Literal

from pydantic import Field, JsonValue

from .domain import InputModel, Strength
from .rent_evidence import monthly_excerpt, read_prices

HANOI_TIME = timezone(timedelta(hours=7))


class CriterionGap(InputModel):
    field: str
    label: str
    value: JsonValue
    strength: Strength | None
    status: Literal["UNKNOWN", "DIFFERS", "OTHER_VALUE"]
    observed: int | float | None = None
    reason: Literal["TOTAL_COST", "COST_SCOPE"] | None = None


class Lead(InputModel):
    title: str
    url: str
    price_quote: str
    rent_vnd: int
    source: str
    evidence: Literal["CARD_ONLY", "MONTHLY_MENTION", "UNCERTAIN_DETAIL"] = "CARD_ONLY"
    publisher_origin: Literal["Facebook"] | None = None
    detail_price_quote: str | None = None
    posted_on: date | None = None
    street_address: str | None = None
    floor_area_m2: float | None = None
    criteria_gaps: list[CriterionGap] = Field(default_factory=list)


TITLE_AREA = re.compile(r"(?<![\w.,])([0-9]+(?:[.,][0-9]+)?)\s*m(?:²|2)(?!\w)", re.IGNORECASE)


def published_floor_area(subject: dict, title: str) -> float | None:
    """Require agreement between the advertised unit title and its structured measurement."""
    about = subject.get("about")
    if not isinstance(about, dict) or about.get("@type") not in (
        "Accommodation",
        "Apartment",
        "Room",
        "House",
        "SingleFamilyResidence",
    ):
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
    measurements = list(TITLE_AREA.finditer(title))
    if any(re.search(r"\d\s*[-–—/]\s*$", title[:m.start()]) for m in measurements):
        return None
    advertised = {float(m[1].replace(",", ".")) for m in measurements}
    return area if advertised == {area} else None


def hard_floor_area(document: dict) -> float | None:
    item = document["items"].get("floor_area.min", {})
    return (
        item["value"] if item.get("state") == "KNOWN" and item.get("strength") == "HARD" else None
    )


def detail_evidence(description: str, rent: int) -> str:
    prices = read_prices(description, omit_metered_rates=True)
    if any(p.upper is None or p.upper > rent for p in prices):
        return "UNCERTAIN_DETAIL"
    monthly = [p for p in prices if p.monthly]
    if monthly and all(p.lower == p.upper == rent for p in monthly):
        return "MONTHLY_MENTION"
    return "UNCERTAIN_DETAIL"


def publication_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    posted = parsed.astimezone(HANOI_TIME).date() if parsed.tzinfo else parsed.date()
    return posted if posted <= datetime.now(HANOI_TIME).date() else None


def price_observation(body: str, rent: int) -> dict:
    evidence = detail_evidence(body, rent) if body else "CARD_ONLY"
    excerpt = monthly_excerpt(body, rent) if evidence == "MONTHLY_MENTION" else None
    if evidence == "MONTHLY_MENTION" and not excerpt:
        evidence = "UNCERTAIN_DETAIL"
    return {"evidence": evidence, "detail_price_quote": excerpt}


def lead_order(row: Lead) -> tuple:
    return (
        row.evidence != "MONTHLY_MENTION",
        -(row.posted_on or date.min).toordinal(),
        row.rent_vnd,
        row.url,
    )
