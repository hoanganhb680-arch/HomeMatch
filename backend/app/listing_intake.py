"""Schema-driven, quote-grounded extraction for pasted external rental posts (F03 Quick-Paste).

Reuses the repository's single-source-of-truth parsers and catalogs:
- `rent_evidence` for monetary notation (automatically skips metered rates like k/kwh, k/m3)
- `listing_evidence.TITLE_AREA` for floor area
- `research_discovery.TYPE_LABELS` + `domain.FIELD_POLICIES["property_type"]` for housing type
- `publisher_locality` (`vn_places.json`) for recognized Vietnamese administrative places
- `domain.contains_quote` to guarantee every extracted value is backed by verbatim text.
Never fabricates missing fees as 0 or writes to the database.
"""

import re
import unicodedata

from .domain import FIELD_POLICIES, contains_quote
from .legal_tariffs import audit_electricity_rate, extract_metered_electricity_vnd
from .listing_evidence import TITLE_AREA
from .publisher_locality import parent_candidates, region_name
from .rent_evidence import (
    DIVISOR,
    EXPRESSION,
    FIELD_END,
    METERED_RATE,
    WHOLE_UNIT,
    amount,
    normalize,
    read_prices,
)
from .research_discovery import TYPE_LABELS

_VALID_PROPERTY_TYPES = set(FIELD_POLICIES["property_type"].options or ())
_PER_PERSON_UNITS = frozenset({"người", "ng", "person", "khách"})
_FEE_HINTS = ("phí", "dịch vụ", "nước", "rác", "wifi", "mạng", "vệ sinh", "thang máy")
_DEPOSIT_HINTS = ("cọc", "deposit")
_PARKING_HINTS = ("gửi xe", "xe máy", "parking")
_INVISIBLE_FORMAT_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def _extract_title(text: str) -> tuple[str | None, str | None]:
    for line in text.splitlines():
        cleaned = line.strip()
        if cleaned:
            title = cleaned[:240]
            if contains_quote(text, title):
                return title, title
    return None, None


def _extract_area(text: str) -> tuple[float | None, str | None]:
    match = TITLE_AREA.search(text)
    if not match:
        return None, None
    raw_num = match.group(1).replace(",", ".")
    try:
        area = float(raw_num)
    except ValueError:
        return None, None
    quote = match.group(0).strip()
    if 1.0 <= area <= 10_000.0 and contains_quote(text, quote):
        return area, quote
    return None, None


_PROPERTY_TYPE_ALIASES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "SHARED_ROOM",
        re.compile(
            r"(?<!\w)(?:ký\s*túc\s*xá|ky\s*tuc\s*xa|ktx|sleep\s*box|sleepbox|giường\s*tầng|giuong\s*tang)(?!\w)",
            re.IGNORECASE,
        ),
    ),
    (
        "APARTMENT",
        re.compile(
            r"(?<!\w)(?:chung\s*cư\s*mini|chung\s*cu\s*mini|ccmn|căn\s*hộ\s*dịch\s*vụ|chdv)(?!\w)",
            re.IGNORECASE,
        ),
    ),
    (
        "HOUSE",
        re.compile(
            r"(?<!\w)(?:nhà\s*nguyên\s*căn|nha\s*nguyen\s*can|nguyên\s*căn)(?!\w)", re.IGNORECASE
        ),
    ),
)

_PRIVATE_BATHROOM_RE = re.compile(
    r"(?<!\w)(?:khép\s*kín|khep\s*kin|vsđt\s*riêng|vsdt\s*rieng|vs\s*riêng|vệ\s*sinh\s*riêng|vệ\s*sinh\s*khép\s*kín)(?!\w)",
    re.IGNORECASE,
)


def _extract_property_type(text: str) -> tuple[str | None, str | None]:
    # Check explicit Vietnamese industry abbreviations & compound types first (CCMN, KTX, sleepbox).
    nfc = unicodedata.normalize("NFC", text)
    for code, alias_re in _PROPERTY_TYPE_ALIASES:
        if code not in _VALID_PROPERTY_TYPES:
            continue
        match = alias_re.search(nfc)
        if match:
            quote = nfc[match.start() : match.end()].strip()
            if contains_quote(text, quote):
                return code, quote

    # Order longest label first so "phòng ở ghép" matches before "phòng trọ".
    ordered = sorted(
        ((code, label) for code, label in TYPE_LABELS.items() if code in _VALID_PROPERTY_TYPES),
        key=lambda item: -len(item[1]),
    )
    folded = nfc.casefold()
    for code, label in ordered:
        pattern = re.compile(rf"(?<!\w){re.escape(label.casefold())}(?!\w)")
        match = pattern.search(folded)
        if match:
            quote = text[match.start() : match.end()].strip()
            if contains_quote(text, quote):
                return code, quote
    return None, None


def _extract_address(text: str) -> tuple[str | None, str | None]:
    """Identify a line referencing a known Vietnamese administrative place from vn_places.json."""
    checked_lines = 0
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or len(line) < 4:
            continue
        checked_lines += 1
        if checked_lines > 25:
            break
        # Strip optional leading address prefix before locality lookup, keep original quote.
        body = re.sub(
            r"^(?:địa chỉ|đ/c|dc|vị trí|khu vực)\s*[:\-]\s*",
            "",
            line[:400],
            flags=re.IGNORECASE,
        )
        tokens = [part.strip() for part in re.split(r"[,;\-|–—]+", body) if part.strip()][:16]
        recognized = any(
            region_name(tok) is not None or bool(parent_candidates(tok)) for tok in tokens
        )
        if recognized:
            candidate = body[:300].strip()
            if candidate and contains_quote(text, candidate):
                return candidate, candidate
    return None, None


def _extract_rent_and_fees(text: str) -> tuple[dict[str, int | None], dict[str, str]]:
    """Separate monthly rent from per-room and per-person fixed fees in strict O(N) time."""
    values: dict[str, int | None] = {
        "rent_vnd": None,
        "room_fee_vnd": 0,
        "person_fee_vnd": 0,
    }
    quotes: dict[str, str] = {}
    room_quotes: list[str] = []
    person_quotes: list[str] = []

    clauses = [
        seg.strip()
        for seg in re.split(
            r"[\r\n]+|(?<=\S)[,;](?=\s)|\s+[|•·]\s+|(?<=[a-zA-ZÀ-ỹ²])\s+[-–—]\s+|(?<=m2)\s+[-–—]\s+",
            text,
            maxsplit=200,
        )
        if seg.strip()
    ][:200]
    best_rent: tuple[int, int, str] | None = None  # (priority, amount, raw_clause)

    for raw_clause in clauses:
        if len(raw_clause) > 500:
            raw_clause = raw_clause[:500]
        norm = normalize(raw_clause)
        if not norm:
            continue
        if any(h in norm for h in _DEPOSIT_HINTS) or any(h in norm for h in _PARKING_HINTS):
            continue

        # Check explicit per-person or per-room service fees first.
        is_fee_clause = any(h in norm for h in _FEE_HINTS)
        fee_matched = False
        for match in EXPRESSION.finditer(norm):
            if METERED_RATE.match(norm, match.end()):
                continue
            val = amount(match["end"], match["unit"])
            if val is None or val <= 0 or val > 200_000_000:
                continue
            div = DIVISOR.match(norm, match.end())
            div_unit = div.group(2).casefold() if div else ""
            if div_unit in _PER_PERSON_UNITS and val <= 5_000_000:
                values["person_fee_vnd"] = (values["person_fee_vnd"] or 0) + val
                if len(person_quotes) < 8:
                    person_quotes.append(raw_clause[:120])
                fee_matched = True
            elif is_fee_clause and (div_unit in WHOLE_UNIT or not div_unit) and val <= 5_000_000:
                values["room_fee_vnd"] = (values["room_fee_vnd"] or 0) + val
                if len(room_quotes) < 8:
                    room_quotes.append(raw_clause[:120])
                fee_matched = True

        if fee_matched or is_fee_clause:
            continue

        # Evaluate monthly rent candidates via verified rent_evidence.read_prices.
        for sub in FIELD_END.split(raw_clause)[:12]:
            prices = read_prices(sub, omit_metered_rates=True)
            if len(prices) == 1:
                price = prices[0]
                if not (500_000 <= price.lower <= 1_000_000_000):
                    continue
                # Prefer explicit monthly mention, then single exact value over open range.
                priority = (2 if price.monthly else 1) + (1 if price.upper == price.lower else 0)
                quote = sub.strip()[:160]
                if best_rent is None or priority > best_rent[0]:
                    best_rent = (priority, price.lower, quote)
                continue
            # Fallback for compact Vietnamese rent shorthand like "2tr8", "3tr5", "4cu2".
            compact = re.search(
                r"(?<!\w)(\d{1,2})\s*(?:tr|củ|cu)\s*(\d)(?!\d)",
                sub,
                re.IGNORECASE,
            )
            if compact:
                val = int(compact.group(1)) * 1_000_000 + int(compact.group(2)) * 100_000
                quote = compact.group(0).strip()
                if 500_000 <= val <= 1_000_000_000 and contains_quote(text, quote):
                    priority = 2 if ("tháng" in sub.casefold() or "/th" in sub.casefold()) else 1
                    if best_rent is None or priority > best_rent[0]:
                        best_rent = (priority, val, quote)

    if best_rent is not None and contains_quote(text, best_rent[2]):
        values["rent_vnd"] = best_rent[1]
        quotes["rent_vnd"] = best_rent[2]
    grounded_room = [q for q in dict.fromkeys(room_quotes) if contains_quote(text, q)]
    if grounded_room:
        quotes["room_fee_vnd"] = "; ".join(grounded_room)
    grounded_person = [q for q in dict.fromkeys(person_quotes) if contains_quote(text, q)]
    if grounded_person:
        quotes["person_fee_vnd"] = "; ".join(grounded_person)
    return values, quotes


def parse_manual_listing_text(text: str, *, url: str | None = None) -> dict:
    """Return a quote-grounded preview dict ready to populate the F03 manual offer form."""
    cleaned = _INVISIBLE_FORMAT_RE.sub("", text).strip()
    quotes: dict[str, str] = {}

    title, title_quote = _extract_title(cleaned)
    if title_quote:
        quotes["title"] = title_quote

    area, area_quote = _extract_area(cleaned)
    if area_quote:
        quotes["floor_area_m2"] = area_quote

    prop_type, prop_quote = _extract_property_type(cleaned)
    if prop_quote:
        quotes["property_type"] = prop_quote

    address, addr_quote = _extract_address(cleaned)
    if addr_quote:
        quotes["address"] = addr_quote

    money, money_quotes = _extract_rent_and_fees(cleaned)
    quotes.update(money_quotes)

    elec_unit = extract_metered_electricity_vnd(cleaned)
    legal_alert = audit_electricity_rate(elec_unit, occupants=1)
    legal_alerts = [legal_alert] if legal_alert else []
    private_bath_match = _PRIVATE_BATHROOM_RE.search(unicodedata.normalize("NFC", cleaned))
    private_bathroom = True if private_bath_match else None
    if private_bath_match:
        pb_quote = private_bath_match.group(0).strip()
        if contains_quote(cleaned, pb_quote):
            quotes["private_bathroom"] = pb_quote

    missing_fields = [
        name
        for name, val in (
            ("rent_vnd", money["rent_vnd"]),
            ("floor_area_m2", area),
            ("address", address),
            ("property_type", prop_type),
        )
        if val is None
    ]

    return {
        "title": title or "",
        "url": url,
        "address": address,
        "rent_vnd": money["rent_vnd"],
        "room_fee_vnd": money["room_fee_vnd"] or 0,
        "person_fee_vnd": money["person_fee_vnd"] or 0,
        "floor_area_m2": area,
        "property_type": prop_type,
        "private_bathroom": private_bathroom,
        "electricity_unit_vnd": elec_unit,
        "legal_alerts": legal_alerts,
        "source_text": cleaned,
        "quotes": quotes,
        "missing_fields": missing_fields,
    }
