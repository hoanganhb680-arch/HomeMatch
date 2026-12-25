"""Read monetary notation, including interval endpoints and divisors, from listing evidence."""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

NUMBER = r"(?:\d{1,3}(?: \d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*)"
UNIT = r"million\s+vnd|thousand\s+vnd|triệu|tr|nghìn|ngàn|k|vnđ|vnd|đồng|đ|₫"
SEPARATOR = r"(?:[-–—]|\bđến\b|\btới\b|\bto\b)"


def _expression(units: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w.,])(?:(?P<start>{NUMBER})\s*(?P<start_unit>{units})?\s*(?:đồng\s*)?"
        rf"{SEPARATOR}\s*)?(?P<end>{NUMBER})\s*(?P<unit>{units})(?!\w)(?:\s+(?:đồng|vnd|vnđ)\b)?",
        re.IGNORECASE,
    )


EXPRESSION = _expression(UNIT)
# A bare scale without an explicit currency can block a shortcut, but
# cannot establish the currency for a positive price verdict.
POSSIBLE_AMOUNT = _expression(UNIT + r"|million|thousand")
DIVISOR = re.compile(
    r"\s*(?:/\s*|\bper\s+|\ba\s+(?=month\b))(?:(\d+)\s*)?([^\W\d_]+)", re.IGNORECASE
)
UNPARSED = re.compile(
    rf"(?<!\w){NUMBER}\s*(?:{UNIT})(?!\w)|(?<!\w)(?:vnd|vnđ|₫)(?!\w)"
    rf"|(?<!\w)\d{{6,}}(?!\w)|\d{{1,3}}(?:[.,]\d{{3}}){{2,}}"
    rf"|\d\s*(?:tr|triệu|k)\d|#\s*{SEPARATOR}\s*\d|\d\s*{SEPARATOR}\s*#|\b\d+\s+#"
)
SCALES = {
    "million vnd": 1_000_000,
    "triệu": 1_000_000,
    "tr": 1_000_000,
    "thousand vnd": 1000,
    "nghìn": 1000,
    "ngàn": 1000,
    "k": 1000,
}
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
        dimensions = set()
        while divisor := DIVISOR.match(text, pos):
            quantity, unit = divisor.groups()
            if quantity not in (None, "1") or (unit not in MONTH and unit not in WHOLE_UNIT):
                return []
            dimension = "time" if unit in MONTH else "unit"
            if dimension in dimensions:
                return []
            dimensions.add(dimension)
            pos = divisor.end()
        if re.match(r"\s*/", text[pos:]):
            return []
        open_upper = (start_only and not match["start"]) or re.match(r"\s*\+", text[pos:])
        prices.append(Price(low, None if open_upper else high, "time" in dimensions))
    return prices


def maximum_verdict(lower: int, upper: int | None, maximum: int) -> str:
    if lower > maximum:
        return "FAIL"
    if upper is not None and upper <= maximum:
        return "PASS"
    return "UNKNOWN"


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


# Closed field labels in a price table, never substrings in prose. In particular,
# deleting words surrounding a scalar before checking its dimension is unsafe.
HEADING_FIELDS = ("giá ", "price ")
RENT_FIELDS = frozenset({"", "rent", "thuê", "giá thuê", "tiền thuê", "giá phòng"})
OTHER_FIELDS = frozenset({"deposit", "fee", "cọc", "tiền cọc", "phí", "phí dịch vụ"})
FIELD_END = re.compile(r"(?:[.;](?=\s|$)|[\r\n])+")


def _field_label(prefix: str) -> str:
    # Strip list punctuation and pictographs, never comparison signs or digits.
    prefix = prefix.rstrip(" :")
    for i, c in enumerate(prefix):
        if not c.isspace() and unicodedata.category(c) not in {"So", "Pd", "Po", "Mn"}:
            return prefix[i:]
    return prefix if prefix and not any(c.isalpha() for c in prefix) else ""


def _separate_charge(prefix: str) -> bool:
    # Only a field label or a parenthesized rate can define a separate charge.
    label = _field_label(prefix)
    if label in OTHER_FIELDS:
        return True
    if prefix.rstrip().endswith(":") and label.split()[:1] == ["phí"]:
        return True
    return prefix.rstrip().endswith("(") and label.rstrip("( ").split()[-1:] == ["fee"]


def competing_amount(text: str, expected: int, *, upper_only: bool = False) -> bool:
    """Detect competing monetary values, never grant a price or infer intent.

    Check separate clauses so a malformed divisor cannot hide a different
    amount elsewhere. Explicit fee fields and metered tariffs are independent.
    """
    for raw in FIELD_END.split(text):
        clause = normalize(raw)
        for match in POSSIBLE_AMOUNT.finditer(clause):
            if METERED_RATE.match(clause, match.end()) or _separate_charge(clause[: match.start()]):
                continue
            unit = match["unit"]
            if unit in {"million", "thousand"}:
                unit += " vnd"
            value = amount(match["end"], unit)
            if match["start"] or value is None or value > expected:
                return True
            if not upper_only and value != expected:
                return True
    return False


def separate_rate_candidate(text: str, expected: int) -> bool:
    """Only route independently dimensioned rates to semantic review.

    A denominator alone is not evidence of a service. It can also refer to
    a berth, a shorter billing period or an unrelated offer.
    """
    clause = normalize(text)
    matches = list(POSSIBLE_AMOUNT.finditer(clause))
    if not matches or competing_amount(clause, expected, upper_only=True):
        return False
    for match in matches:
        rate = DIVISOR.match(clause, match.end())
        if (
            match["start"]
            or not rate
            or rate[2] in MONTH
            or DIVISOR.match(clause, rate.end())
            or clause[rate.end() :].lstrip().startswith("/")
        ):
            return False
    return True


def _scalar(raw: str, *, allow_heading: bool) -> tuple[Price, str] | None:
    text = normalize(raw)
    match = EXPRESSION.search(text)
    if not match:
        return None
    label = _field_label(text[: match.start()])
    end = match.end()
    while unit := DIVISOR.match(text, end):
        end = unit.end()
    if label not in RENT_FIELDS or end != len(text):
        if not allow_heading:
            return None
        # A headline can corroborate a labeled detail field but cannot on its
        # own establish the rent. Require an isolated key/value section.
        sections = re.split(r"\s+[–—|•-]\s+|,\s+", text)
        amounts = [v for v in sections if EXPRESSION.search(v)]
        if len(amounts) != 1 or not amounts[0].startswith(HEADING_FIELDS):
            return None
        return _scalar(amounts[0].split(" ", 1)[1], allow_heading=False)
    prices = read_prices(text)
    if len(prices) != 1:
        return None
    return prices[0], label


@dataclass(frozen=True)
class RentTable:
    prices: list[Price]
    monthly_line: str | None

    def compare(self, rent: int, structured_monthly: bool = False) -> str:
        if any(p.lower > rent or (p.upper is not None and p.upper < rent) for p in self.prices):
            return "CONFLICT"
        if any(p.lower != rent or p.upper != rent for p in self.prices):
            return "UNKNOWN"
        return "VERIFIED" if structured_monthly or self.monthly_line else "UNKNOWN"

    def excerpt(self) -> str | None:
        # Return only the matched scalar, preserving the source spelling.
        if not self.monthly_line:
            return None
        match = EXPRESSION.search(self.monthly_line)
        return self.monthly_line[match.start() :].strip() if match else None


def _cells(source: str):
    """Retain sentence boundaries so a soft wrap isn't treated as a complete field."""
    start = 0
    for boundary in FIELD_END.finditer(source):
        raw = source[start : boundary.start()]
        if raw.strip():
            yield raw, normalize(raw), boundary.group()[0] in ".;"
        start = boundary.end()
    if source[start:].strip():
        yield source[start:], normalize(source[start:]), True


def read_rent_table(source: str, *, allow_heading: bool = False) -> RentTable | None:
    """Read a price table. Unknown monetary prose invalidates whole-unit inference."""
    rents = []
    headings = []
    labeled = False
    monthly_line = None
    cells = list(_cells(source))
    for index, (raw, field, terminated) in enumerate(cells):
        match = EXPRESSION.search(field)
        if not match:
            if UNPARSED.search(field):
                return None
            continue
        if EXPRESSION.search(field, match.end()) or UNPARSED.search(EXPRESSION.sub(" # ", field)):
            return None
        if METERED_RATE.match(field, match.end()) or _separate_charge(field[: match.start()]):
            continue
        scalar = _scalar(raw, allow_heading=False)
        if scalar:
            price, label = scalar
            # A line break may separate a value from its heading or unit.
            # Only a self-contained field can override that surrounding context.
            if not label and index:
                label = _field_label(cells[index - 1][1])
                if not label or label not in RENT_FIELDS:
                    return None
            following = cells[index + 1][1] if index + 1 < len(cells) else ""
            if following.startswith(("/", "+", "(", "[", "*", "–", "—", "±", "÷", "×")):
                return None
            # Unlabelled prose on the next line may complete the unit. Keep the
            # amount for contradiction checks, not as standalone proof of rent.
            complete = (
                terminated
                or not following
                or ":" in following
                or EXPRESSION.search(following)
                or re.search(r"\d\s*%", following)
            )
            if complete and price.monthly and (label or not monthly_line):
                monthly_line = raw
                labeled = bool(label)
            rents.append(price)
        else:
            heading = _scalar(raw, allow_heading=True)
            if not heading:
                return None
            headings.append(heading[0])
    if headings and not (allow_heading or labeled):
        return None
    return RentTable(rents + headings, monthly_line)


def monthly_verdict(
    source: str, rent: int, *, structured_monthly: bool = False, allow_heading: bool = False
) -> str:
    table = read_rent_table(source, allow_heading=allow_heading)
    return table.compare(rent, structured_monthly) if table else "UNKNOWN"
