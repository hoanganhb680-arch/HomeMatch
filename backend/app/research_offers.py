"""Bound evidence to a single advertised option; never infer cross-listing identity."""

import hashlib
import re
from dataclasses import dataclass

from .listing_evidence import TITLE_AREA, Lead, single_title_area
from .rent_evidence import EXPRESSION, MONTH, WHOLE_UNIT, amount, normalize, read_prices

# Structured field names and dimensions, not intent matching on conversation text.
_AREA_LABEL = re.compile(r"(?:floor area|area|diện tích)\s*:\s*")
_AREA = re.compile(r"(\d{1,4}(?:[.,]\d{1,2})?)\s*m2")
_ROOM = re.compile(
    r"([a-z]{1,6}[-.]?\d{1,6}[a-z]?)\s*(?:[:|–-]\s*|\s+)(\d{1,4}(?:[.,]\d{1,2})?)\s*m2(?:\s*[|:–-]\s*|\s+)(.+)"
)
_PERSON = {"người", "person"}


def numeric(text: str) -> float:
    return float(text.replace(",", "."))


def repeated_area(body: str, title: str):
    """Bind one measurement to the same introductory noun phrase in both records."""
    title_match = TITLE_AREA.search(title)
    matches = list(TITLE_AREA.finditer(body))
    if not title_match or len(matches) != 1 or single_title_area(title) is None:
        return None
    match = matches[0]
    head = normalize(title[: title_match.start()])
    description = normalize(body[: match.start()]).removesuffix(" of")
    if not head or head != description or len(head) > 80:
        return None
    value = single_title_area(body)
    if value is None:
        return None
    return value, body[: match.end()]


def area_evidence(body: str, title: str, *, structured: float | None = None) -> dict:
    fields = []
    ambiguous = False
    for raw in body.splitlines():
        line = normalize(raw).lstrip("•-– ").rstrip(".")
        if label := _AREA_LABEL.match(line):
            if match := _AREA.fullmatch(line[label.end() :]):
                fields.append((numeric(match[1]), raw.strip()))
            else:
                ambiguous = True
    title_area = single_title_area(title)
    if not fields and not ambiguous and (repeated := repeated_area(body, title)):
        fields.append(repeated)
    if not fields and structured is None:
        return {}
    values = {v for v, _ in fields}
    values.update(numeric(m[1]) for m in TITLE_AREA.finditer(title))
    if structured is not None:
        values.add(structured)
    if ambiguous or len(values) > 1:
        return {
            "floor_area_m2": None,
            "conflicting_fields": ["floor_area.min", "floor_area.target"],
        }
    if not fields or not title_area:
        return {}
    value, excerpt = fields[0]
    return {
        "floor_area_m2": value,
        "area_locator": "description.area + title",
        "area_excerpt": excerpt,
    }


@dataclass(frozen=True)
class RoomLine:
    code: str
    area: float
    rent: int
    room_fee: int
    person_fee: int
    excerpt: str


def parse_line(line: str) -> RoomLine | None:
    match = _ROOM.fullmatch(normalize(line))
    if not match or numeric(match[2]) <= 0 or len(line) > 240:
        return None
    base, *extras = match[3].split("+")
    rent, *units = [s.strip() for s in base.split("/")]
    money = EXPRESSION.fullmatch(rent)
    if not money or money["start"] or not units or units[-1] not in MONTH:
        return None
    if len(units) > 2 or len(units) == 2 and units[0] not in WHOLE_UNIT:
        return None
    price = amount(money["end"], money["unit"])
    if not price:
        return None
    fees = {}
    for extra in extras:
        parts = [s.strip() for s in extra.split("/")]
        if len(parts) != 3 or parts[2] not in MONTH or parts[1] not in WHOLE_UNIT | _PERSON:
            return None
        kind = "room" if parts[1] in WHOLE_UNIT else "person"
        charge = EXPRESSION.fullmatch(parts[0])
        if kind in fees or not charge or charge["start"]:
            return None
        fee = amount(charge["end"], charge["unit"])
        if fee is None:
            return None
        fees[kind] = fee
    return RoomLine(
        match[1].upper(), numeric(match[2]), price, fees.get("room", 0), fees.get("person", 0), line
    )


def split_offers(row: Lead, body: str) -> list[Lead]:
    """Split only a complete table of independently priced options.

    No prose stripped: an unknown qualifier can apply to every line. A malformed
    table cannot be repaired by pairing the cheapest rent with the largest size.
    """
    lines = [s.strip() for s in re.split(r"\r?\n|;\s*|\.\s+", body) if s.strip()]
    if not 2 <= len(lines) <= 40 or "budget.max" in row.conflicting_fields:
        return []
    prices = read_prices(row.price_quote)
    if len(prices) != 1:
        return []
    by_code = {}
    for line in lines:
        room = parse_line(line)
        if room is None or room.code in by_code:
            return []
        by_code[room.code] = room
    bound = prices[0]
    rents = [r.rent for r in by_code.values()]
    if min(rents) < bound.lower or (bound.upper is not None and max(rents) > bound.upper):
        return []
    rows = []
    for room in by_code.values():
        key = hashlib.sha256(
            f"{row.source}\0{row.publication_id or row.url}\0{room.code}".encode()
        ).hexdigest()
        rows.append(
            row.model_copy(
                update={
                    "offer_id": key,
                    "room_code": room.code,
                    "title": f"{room.code} · {row.title}",
                    "rent_vnd": room.rent,
                    "room_fee_vnd": room.room_fee,
                    "person_fee_vnd": room.person_fee,
                    "offer_excerpt": room.excerpt,
                    "detail_price_quote": room.excerpt,
                    "area_excerpt": room.excerpt,
                    "floor_area_m2": room.area,
                    "price_locator": "description.room",
                    "area_locator": "description.room",
                    "range_card": False,
                    "evidence": "MONTHLY_MENTION",
                    "published_monthly_vnd": None,
                    "amenity_facts": {},
                    "physical_unit": None,
                    "conflicting_fields": [],
                }
            )
        )
    return rows
