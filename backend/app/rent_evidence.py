"""Read monetary notation, including interval endpoints and divisors, from listing evidence."""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

NUMBER = r"(?:\d{1,3}(?: \d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*)"
UNIT = r"triệu|tr|nghìn|ngàn|k|vnđ|vnd|đồng|đ|₫"
SEPARATOR = r"(?:[-–—]|\bđến\b|\btới\b|\bto\b)"
EXPRESSION = re.compile(
    rf"(?<![\w.,])(?:(?P<start>{NUMBER})\s*(?P<start_unit>{UNIT})?\s*(?:đồng\s*)?"
    rf"{SEPARATOR}\s*)?(?P<end>{NUMBER})\s*(?P<unit>{UNIT})(?!\w)(?:\s+(?:đồng|vnd|vnđ)\b)?",
    re.IGNORECASE,
)
DIVISOR = re.compile(r"\s*(?:/\s*|\bper\s+)(?:(\d+)\s*)?([^\W\d_]+)", re.IGNORECASE)
UNPARSED = re.compile(
    rf"(?<!\w)(?:{UNIT})(?!\w)|(?<!\w)\d{{6,}}(?!\w)|\d{{1,3}}(?:[.,]\d{{3}}){{2,}}"
    rf"|\d\s*(?:tr|triệu|k)\d|#\s*{SEPARATOR}\s*\d|\d\s*{SEPARATOR}\s*#|\b\d+\s+#"
)
SCALES = {"triệu": 1_000_000, "tr": 1_000_000, "nghìn": 1000, "ngàn": 1000, "k": 1000}
MONTH = {"tháng", "month"}
WHOLE_UNIT = {"phòng", "room", "căn", "unit"}
# Explicit utility dimensions after NFKC normalization (m³ becomes m3).
METERED_RATE = re.compile(r"\s*/\s*(?:kwh|m3|khối|số)(?![\w/]|\s*/)")


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def amount(number: str, unit: str) -> int | None:
    number = number.replace(" ", "")
    if len(number) > 18:
        return None
    scale = SCALES.get(unit, 1)
    if scale == 1:
        if not re.fullmatch(r"\d+|\d{1,3}([.,])\d{3}(?:\1\d{3})*", number):
            return None
        return int(number.replace(".", "").replace(",", ""))
    if not re.fullmatch(r"\d+(?:[.,]\d{1,2})?", number):
        return None
    return int(Decimal(number.replace(",", ".")) * scale)


@dataclass(frozen=True)
class Price:
    lower: int
    upper: int | None
    monthly: bool


def read_prices(text: str, *, omit_metered_rates: bool = False) -> list[Price]:
    """Return no observations when any monetary expression has an uncertain interpretation."""
    text = normalize(text)
    if UNPARSED.search(EXPRESSION.sub(" # ", text)):
        return []
    prices = []
    for match in EXPRESSION.finditer(text):
        if omit_metered_rates and METERED_RATE.match(text, match.end()):
            continue
        high = amount(match["end"], match["unit"])
        low = (
            amount(match["start"], match["start_unit"] or match["unit"]) if match["start"] else high
        )
        if low is None or high is None or low > high:
            return []
        prefix = text[: match.start()].rstrip()
        if prefix.endswith(("<", "<=", "≤", "≈", "~")):
            # This observation type cannot express an upper-only or approximate price.
            return []
        start_only = re.search(r"(?:\btừ|\bfrom|≥|>=?)$", prefix)
        pos = match.end()
        monthly = False
        while divisor := DIVISOR.match(text, pos):
            quantity, unit = divisor.groups()
            if quantity not in (None, "1") or (unit not in MONTH and unit not in WHOLE_UNIT):
                return []
            monthly |= unit in MONTH
            pos = divisor.end()
        if re.match(r"\s*/", text[pos:]):
            return []
        open_upper = (start_only and not match["start"]) or re.match(r"\s*\+", text[pos:])
        prices.append(Price(low, None if open_upper else high, monthly))
    return prices


def monthly_excerpt(text: str, rent: int) -> str | None:
    for match in EXPRESSION.finditer(text):
        end = match.end()
        while divisor := DIVISOR.match(text, end):
            end = divisor.end()
        excerpt = text[match.start() : end]
        if read_prices(excerpt) == [Price(rent, rent, True)]:
            return excerpt
    return None


def supports_bounds(source: str, quote: str, lower: int, upper: int | None) -> bool:
    expected = {lower} if upper is None else {lower, upper}
    for text in (source, quote):
        prices = read_prices(text)
        observed = {
            value for price in prices for value in (price.lower, price.upper) if value is not None
        }
        if observed != expected or (upper is not None and any(p.upper is None for p in prices)):
            return False
        if upper is not None and not any(p.lower == lower and p.upper == upper for p in prices):
            return False
    return True
