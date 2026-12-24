"""Public Hausto API and attributed Markdown. Never follow upstream/contact links."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from urllib.parse import urldefrag
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt

from .listing_evidence import Lead
from .publisher_locality import region_key

SOURCE = "Hausto"
ENDPOINT = "https://gbgrwjdmytaksrztcyzs.supabase.co/functions/v1/public-property-search"
PREFIX = "https://www.hausto.com/property/"
# Publisher API vocabulary, not a restriction on the user's search.
CITIES = {"ho-chi-minh": "hcmc", "ha-noi": "hanoi", "da-nang": "danang"}
PAGE = 20


def property_url(raw: object) -> str | None:
    if not isinstance(raw, str) or not raw.startswith(PREFIX) or len(raw) > 2048:
        return None
    if any(ch.isspace() or ord(ch) < 32 for ch in raw):
        return None
    clean = urldefrag(raw)[0]
    try:
        canonical = PREFIX + str(UUID(clean[len(PREFIX) :]))
    except ValueError:
        return None
    return canonical if clean == canonical else None


def location_parts(location: str):
    *parts, city = (part.strip() for part in location.split(","))
    city = city.removesuffix(" City")
    if region_key(city) not in CITIES:
        raise ValueError("unknown publisher region")
    label = parts[-1] if parts else ""
    district = (
        label.removeprefix("District ").removesuffix(" District")
        if label.startswith("District ") or label.endswith(" District")
        else ""
    )
    return city, district


class Card(BaseModel):
    id: UUID
    url: str
    title: str = Field(min_length=1, max_length=512)
    price_vnd: StrictInt = Field(gt=0, le=10**12)
    location: str = Field(min_length=1, max_length=512)
    size: str | None = None


async def search(reads, city: str, offset: int, ceiling: int | None):
    response = await reads.get(ENDPOINT, params={"city": city, "offset": offset, "limit": PAGE})
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise TypeError("unexpected catalogue response")
    records = payload["results"]
    cards = {}
    disputes = set()
    invalid = False
    for raw in records:
        try:
            card = Card.model_validate(raw)
            region, _ = location_parts(card.location)
            if card.url != PREFIX + str(card.id) or CITIES[region_key(region)] != city:
                raise ValueError("mismatched property")
        except ValueError:
            invalid = True
            continue
        if card.url in cards and cards[card.url] != card:
            disputes.add(card.url)
        cards[card.url] = card
    rows = []
    for url, card in cards.items():
        if url in disputes or (ceiling is not None and card.price_vnd > ceiling):
            continue
        region, district = location_parts(card.location)
        size = None
        if card.size:
            try:
                size = float(quantity(card.size, " m²")) or None
            except ValueError:
                pass
        rows.append(
            Lead(
                published_region=region,
                published_district=district or None,
                floor_area_m2=size,
                url=url,
                publication_id=str(card.id),
                title=card.title,
                source=SOURCE,
                rent_vnd=card.price_vnd,
                price_quote=f"{card.price_vnd} VND",
                street_address=card.location,
            )
        )
    total = payload.get("total")
    more = type(total) is int and len(records) > 0 and offset + len(records) < total
    return len(records), rows, more, invalid or bool(disputes)


def quantity(text: str, suffix: str) -> Decimal:
    if not text.endswith(suffix):
        raise ValueError("unexpected unit")
    value = text.removesuffix(suffix).strip()
    if not value.isascii() or not value.replace(".", "", 1).isdigit() or len(value) > 15:
        raise ValueError("ambiguous amount")
    try:
        return Decimal(value)
    except InvalidOperation as error:
        raise ValueError("invalid number") from error


async def detail(reads, url, card, ceiling):
    if not url or property_url(url) != url:
        raise ValueError("untrusted property link")
    response = await reads.request("detail", "GET", url, headers={"Accept": "text/markdown"})
    response.raise_for_status()
    if not response.headers.get("content-type", "").startswith("text/markdown"):
        raise ValueError("missing property document")
    lines = [s.strip() for s in response.text.splitlines() if s.strip()]
    heading = next((i for i, s in enumerate(lines) if s.startswith("## ")), None)
    if heading is None or heading + 3 >= len(lines):
        raise ValueError("incomplete property summary")
    title, location, quote, info = lines[heading : heading + 4]
    title = title.removeprefix("## ").strip()
    if not title or f"# {title} - {location}" not in lines[:heading]:
        raise ValueError("inconsistent listing header")
    city, district = location_parts(location)
    rent = quantity(quote, "M VND /mo") * 1000000
    if rent != int(rent) or not 0 < rent <= 10**12:
        raise ValueError("invalid monthly price")
    locator = "Hausto property summary"
    if card:
        # The API supplies exact VND. The public property page renders tenths
        # of a million. Compare the rendering, never round a budget or price.
        exact = Decimal(card.rent_vnd)
        rendered = exact.quantize(Decimal("1E5"), rounding=ROUND_HALF_UP)
        if rent not in (exact, rendered) or card.street_address != location or card.title != title:
            raise ValueError("listing changed between catalogue and detail")
        if exact != rent:
            quote = f"{card.price_quote} · {quote}"
        rent = exact
        locator = "Hausto price_vnd + property summary"
    else:
        # A web-only hit may be rounded. It cannot settle a precise ceiling.
        locator = "Hausto rounded property summary"
    if ceiling is not None and rent > ceiling:
        return None
    size = None
    if info.endswith(" m²") and " · " in info:
        amount = quantity(info.split(" · ")[-1], " m²")
        if amount > 0:
            size = float(amount)
    # The monthly display does not prove a whole-unit price, fees or vacancy.
    return Lead(
        url=url,
        source=SOURCE,
        title=title,
        publication_id=url[len(PREFIX) :],
        rent_vnd=int(rent),
        price_quote=quote,
        price_locator=locator,
        published_monthly_vnd=int(rent),
        evidence="UNCERTAIN_DETAIL",
        published_region=city,
        published_district=district or None,
        floor_area_m2=size,
        area_locator="Hausto property summary",
        area_excerpt=info if size else None,
        observed_at=datetime.now(UTC),
    )
