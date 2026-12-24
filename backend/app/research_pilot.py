"""Discover attributed rentals within the per-source read budgets."""

import asyncio
import json
import re
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urldefrag

import httpx
from bs4 import BeautifulSoup, NavigableString, Tag
from pydantic import Field

from .domain import InputModel, Versions
from .listing_evidence import (
    RENTAL_UNIT_TYPES,
    TITLE_AREA,
    Lead,
    amenity_observations,
    lead_order,
    price_observation,
    publication_date,
    published_floor_area,
    published_point,
)
from .publisher_locality import area_key, district_key
from .rent_evidence import HEADING_FIELDS, WHOLE_UNIT, normalize, read_prices, supports_bounds
from .research_geo import PlaceQuery, lookup_places
from .research_local import PORTAL_PRICE
from .research_matching import assess_leads, criterion_finding
from .research_offers import area_evidence, split_offers
from .research_plan import form_search_document
from .research_ranking import across_districts, portal_district, shortlists
from .research_web import WebDiscovery, publisher_url

# Public facade for discovery, offline replay and historical evaluation tools.
__all__ = [
    "across_districts",
    "assess_leads",
    "campus_leads",
    "discover",
    "form_search_document",
    "read_campus",
    "shortlists",
]

PORTAL = "https://trohanoi.com"
PORTAL_REGION = "Hà Nội"
DETAIL_CONCURRENCY = 5
DETAIL_BUDGET = 15


class PilotRequest(InputModel):
    max_rent_vnd: int = Field(strict=True, gt=0, le=1_000_000_000)
    expected_versions: Versions | None = None


class HanoiSearchRequest(PilotRequest):
    max_rent_vnd: int | None = Field(default=None, strict=True, gt=0, le=1_000_000_000)
    area: str | None = Field(default=None, max_length=160)


def listing_subject(page: BeautifulSoup, url: str) -> dict:
    for script in page.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.get_text())
        except (ValueError, RecursionError):
            continue
        nodes = data.get("@graph", [data]) if isinstance(data, dict) else data
        if not isinstance(nodes, list):
            continue
        for node in nodes:
            if (
                isinstance(node, dict)
                and node.get("@type") == "RealEstateListing"
                and node.get("url") == url
            ):
                return node
    return {}


def same_amount(raw: object, expected: int) -> bool:
    try:
        parsed = Decimal(str(raw))
        return parsed.is_finite() and parsed == expected
    except InvalidOperation:
        return False


def contradicts_rent(offer: dict, rent: int) -> bool:
    spec = offer.get("priceSpecification")
    if spec is not None and not isinstance(spec, dict):
        return True
    spec = spec or {}
    if spec.get("unitCode", "MON") != "MON":
        return True
    if "referenceQuantity" in spec:
        quantity = spec["referenceQuantity"]
        if (
            not isinstance(quantity, dict)
            or quantity.get("unitCode") != "MON"
            or not same_amount(quantity.get("value"), 1)
        ):
            return True
    for source in (offer, spec):
        if source.get("priceCurrency", "VND") != "VND":
            return True
        for field in ("price", "lowPrice", "highPrice", "minPrice", "maxPrice"):
            if field in source and not same_amount(source[field], rent):
                return True
    return False


def description_text(page: BeautifulSoup) -> str:
    """Keep inline modifiers attached to their value. Only br creates a new row."""

    def paragraph(node: Tag) -> str:
        return "".join(
            str(part) if type(part) is NavigableString else "\n"
            for part in node.descendants
            if type(part) is NavigableString or (isinstance(part, Tag) and part.name == "br")
        ).strip()

    return "\n".join(paragraph(node) for node in page.select("p.detail-copy"))


def unit_price_field(
    body: str, row: Lead, area: float, address: dict, context: tuple[str, ...]
) -> dict | None:
    """Parse a unit + address + scalar record only with matching publisher metadata.

    Never drop free prose surrounding a monetary expression. The address span
    must be accounted for by the structured address, not arbitrary title text.
    """
    size = TITLE_AREA.search(body)
    title_size = TITLE_AREA.search(row.title)
    if not size or not title_size or len(TITLE_AREA.findall(body)) != 1:
        return None
    unit = normalize(body[: size.start()])
    if unit not in WHOLE_UNIT or unit != normalize(row.title[: title_size.start()]):
        return None
    if float(size[1].replace(",", ".")) != area:
        return None
    tail = body[size.end() :]
    # A publisher sentence may be followed by other sections. Keep them
    # attached for the same ambiguity/contradiction checks as any price table.
    headings = "|".join(re.escape(label.strip()) for label in HEADING_FIELDS)
    parts = re.split(rf",\s+(?=(?:{headings})\s)", tail, flags=re.IGNORECASE)
    if len(parts) != 2:
        return None
    location = re.sub(r"^(?:tại|at)\s+", "", parts[0].strip(), flags=re.IGNORECASE)
    place = area_key(location)
    address_keys = [
        area_key(address[key])
        for key in ("streetAddress", "addressLocality", "addressRegion")
        if isinstance(address.get(key), str)
    ]
    if not place or not any(
        key and f"-{place}-" in f"-{key}-" for key in address_keys + ["-".join(address_keys)]
    ):
        return None
    field = parts[-1].strip()
    if not normalize(field).startswith(HEADING_FIELDS):
        return None
    if re.search(r"[<>≈~≤≥/+×]", location):
        return None
    result = price_observation(field.split(maxsplit=1)[1], row.rent_vnd, context=context)
    if result["evidence"] == "MONTHLY_MENTION":
        return {
            **result,
            "price_locator": "about.floorSize + address + description + offers.priceSpecification",
        }
    return None


def portal_observation(
    page: BeautifulSoup, subject: dict, row: Lead, *, structured_only=False
) -> Lead | None:
    offer = subject.get("offers", {})
    availability = (
        str(offer.get("availability", "") if isinstance(offer, dict) else "")
        .rstrip("/")
        .rsplit("/", 1)[-1]
    )
    if availability in ("SoldOut", "OutOfStock", "Discontinued"):
        return None
    about = subject.get("about")
    address = about.get("address") if isinstance(about, dict) else None
    street = address.get("streetAddress") if isinstance(address, dict) else None
    location = {}
    if (
        isinstance(address, dict)
        and about.get("@type") in RENTAL_UNIT_TYPES
        and address.get("@type") == "PostalAddress"
        and (
            address.get("addressCountry") == "VN"
            and isinstance(address.get("addressLocality"), str)
            and isinstance(address.get("addressRegion"), str)
        )
    ):
        location = {
            "published_locality": address["addressLocality"],
            "published_region": address["addressRegion"],
        }
    is_facebook = any(
        normalize(label.get_text()) == "facebook" for label in page.select(".detail-source strong")
    )
    body = description_text(page)
    structured_area = published_floor_area(subject, None if structured_only else row.title)
    measured = {} if structured_only else area_evidence(body, row.title, structured=structured_area)
    facts, conflicts = amenity_observations(about) if isinstance(about, dict) else ({}, [])
    conflicts.extend(measured.pop("conflicting_fields", []))
    context = (row.title, row.price_quote, str(subject.get("name") or ""))
    observation = (
        {
            "evidence": "UNCERTAIN_DETAIL",
            "detail_price_quote": None,
            "area_locator": "about.floorSize",
        }
        if structured_only
        else price_observation(body, row.rent_vnd, context=context)
    )
    if not isinstance(offer, dict) or contradicts_rent(offer, row.rent_vnd):
        observation = {"evidence": "UNCERTAIN_DETAIL", "detail_price_quote": None}
        if isinstance(offer, dict):
            conflicts.extend(["budget.max", "budget.target"])
    elif observation["evidence"] != "MONTHLY_MENTION" and not row.range_card:
        spec = offer.get("priceSpecification") or {}
        if (
            spec.get("unitCode") == "MON"
            and spec.get("priceCurrency") == "VND"
            and same_amount(spec.get("price"), row.rent_vnd)
            and same_amount(offer.get("price"), row.rent_vnd)
        ):
            bound = None
            if (
                not structured_only
                and structured_area
                and location
                and "floor_area.min" not in conflicts
            ):
                bound = unit_price_field(body, row, structured_area, address, context)
            observation.update(
                bound
                or {
                    "published_monthly_vnd": row.rent_vnd,
                    "price_locator": PORTAL_PRICE,
                }
            )
    return row.model_copy(
        update={
            "observed_at": datetime.now(UTC),
            "publisher_origin": "Facebook" if is_facebook else None,
            **observation,
            **location,
            "published_point": published_point(about) if isinstance(about, dict) else None,
            "amenity_facts": facts,
            "conflicting_fields": conflicts,
            "posted_on": publication_date(subject.get("datePosted")) or row.posted_on,
            "street_address": street if isinstance(street, str) else None,
            "floor_area_m2": None if "floor_area.min" in conflicts else structured_area,
            **(measured if not isinstance(about, dict) or "floorSize" not in about else {}),
        }
    )


async def read_portal_offers(client, card: Lead, *, reader=None) -> list[Lead]:
    response = await client.get(card.url)
    if response.status_code in (404, 410):
        return []
    response.raise_for_status()
    page = BeautifulSoup(response.text, "html.parser")
    row = portal_observation(
        page, listing_subject(page, card.url), card, structured_only=reader is not None
    )
    if not row:
        return []
    if reader is not None:
        return await reader(row, description_text(page))
    variants = split_offers(row, description_text(page))
    if variants or card.range_card:
        return variants
    return [row]


async def check_detail(client: httpx.AsyncClient, row: Lead) -> Lead | None:
    try:
        res = await client.get(row.url)
        if res.status_code in (404, 410):
            return None
        res.raise_for_status()
        page = BeautifulSoup(res.text, "html.parser")
        return portal_observation(page, listing_subject(page, row.url), row)
    except httpx.HTTPError:
        return row


async def read_discovered_room(
    client: httpx.AsyncClient, url: str, ceiling: int | None, *, structured_only=False
):
    if publisher_url(url) != url:
        return None
    response = await client.get(url)
    response.raise_for_status()
    page = BeautifulSoup(response.text, "html.parser")
    subject = listing_subject(page, url)
    offer = subject.get("offers")
    about = subject.get("about")
    title = subject.get("name") or (about.get("name") if isinstance(about, dict) else None)
    if not isinstance(title, str) or not isinstance(offer, dict):
        return None
    raw = str(offer.get("price", ""))
    if not raw.isascii() or not raw.isdigit() or len(raw) > 10:
        return None
    rent = int(raw)
    quote = f"{rent} VND"
    if (
        not rent
        or (ceiling is not None and rent > ceiling)
        or contradicts_rent(offer, rent)
        or (not structured_only and not supports_bounds(f"{title}. {quote}", quote, rent, rent))
    ):
        return None
    row = Lead(
        title=title,
        url=url,
        source="Trọ Hà Nội",
        rent_vnd=rent,
        price_quote=quote,
        discovered_via="SearXNG · Mwmbl",
    )
    return portal_observation(page, subject, row, structured_only=structured_only)


def campus_leads(
    html: str, ceiling: int | None, *, include_intervals: bool = False, structured_only=False
) -> tuple[int, list[Lead]]:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("article.listing")
    if not cards:
        if soup.select_one("main .empty-state"):
            return 0, []
        raise ValueError("Listing layout unavailable")
    leads = []
    for card in cards:
        link, price = card.select_one("h3 a[href]"), card.select_one(".ink-price-value")
        if not link or not price:
            continue
        href = str(link["href"])
        if not href.startswith("/ha-noi/") or "\\" in href:
            continue
        quote = price.get_text(" ", strip=True)
        title = link.get_text(" ", strip=True)
        posted = card.select_one("time[datetime]")
        prices = read_prices(quote)
        if len(prices) != 1 or not prices[0].monthly:
            continue
        rent = prices[0].lower
        interval = prices[0].upper != rent
        if interval and not include_intervals:
            continue
        if (
            rent
            and (ceiling is None or rent <= ceiling)
            and (
                structured_only
                or supports_bounds(f"{title}. {quote}", quote, rent, prices[0].upper)
            )
        ):
            leads.append(
                Lead(
                    title=title,
                    url=urldefrag("https://trohanoi.com" + href).url,
                    price_quote=quote,
                    range_card=interval,
                    rent_vnd=rent,
                    source="Trọ Hà Nội",
                    posted_on=publication_date(posted.get("datetime")) if posted else None,
                )
            )
    return len(cards), leads


async def hanoi_page(client: httpx.AsyncClient, area: str, *, alternatives=None) -> httpx.URL:
    if not area:
        return httpx.URL(PORTAL + "/ha-noi")
    key = district_key(area) or area_key(area)
    try:
        directory = await client.get(PORTAL + "/khu-vuc")
        directory.raise_for_status()
        if alternatives is not None:
            from .research_discovery import directory_paths

            alternatives.extend(directory_paths(directory.text, area))
        for link in BeautifulSoup(directory.text, "html.parser").select("main a[href]"):
            path = link.get("href")
            if path in (f"/ha-noi/{key}", f"/gan-{key}") and key:
                return httpx.URL(PORTAL + path)
    except httpx.HTTPError:
        pass
    return httpx.URL(PORTAL + "/tim-phong", params={"q": area})


def missing_district_pages(directory: str, rows: list[Lead]) -> list[str]:
    page = BeautifulSoup(directory, "html.parser")
    published = {a.get("href") for a in page.select("main .directory a[href]")}
    covered = {portal_district(row) for row in rows}
    mentions: Counter[str] = Counter()
    for tr in page.select("table tbody tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) >= 3:
            mentions.update(
                area_key(name) for name in cells[2].get_text(" ", strip=True).split(",")
            )
    paths = [f"/ha-noi/{slug}" for slug, _ in mentions.most_common() if slug not in covered]
    return [PORTAL + path for path in paths if path in published][:3]


async def read_campus(
    client: httpx.AsyncClient,
    ceiling: int | None,
    area: str | None = None,
    pages_read: list[str] | None = None,
    *,
    web: WebDiscovery | None = None,
    detail_limit: int | None = None,
):
    if detail_limit is None:
        detail_limit = DETAIL_BUDGET
    url = await hanoi_page(client, area or "")
    response = await client.get(url)
    response.raise_for_status()
    count, rows = campus_leads(response.text, ceiling)
    if pages_read is not None:
        pages_read.append(str(url))
    if area is not None and not url.query:
        next_path = url.path + "?page=2"
        page = BeautifulSoup(response.text, "html.parser")
        if any(a.get("href") == next_path for a in page.select("a[rel~=next]")):
            try:
                more = await client.get(PORTAL + next_path)
                more.raise_for_status()
                extra, candidates = campus_leads(more.text, ceiling)
            except (httpx.HTTPError, ValueError):
                pass
            else:
                rows.extend(candidates)
                count += extra
                if pages_read is not None:
                    pages_read.append(PORTAL + next_path)
    if area == "":
        try:
            directory = await client.get(PORTAL + "/khu-vuc")
            directory.raise_for_status()
            extra_pages = missing_district_pages(directory.text, rows)
        except httpx.HTTPError:
            extra_pages = []
        responses = await asyncio.gather(
            *(client.get(page_url) for page_url in extra_pages), return_exceptions=True
        )
        for result in responses:
            if not isinstance(result, httpx.Response) or not result.is_success:
                continue
            try:
                extra, candidates = campus_leads(result.text, ceiling)
            except ValueError:
                continue
            count += extra
            rows.extend(candidates)
            if pages_read is not None:
                pages_read.append(str(result.url))
    unique = {row.url: row for row in rows}
    ordered = sorted(unique.values(), key=lead_order)
    if area == "":
        ordered = across_districts(ordered)
    # Reserve existing detail slots for genuinely new URLs; duplicate hits spend no read.
    extra_urls = (
        [url for url in web.urls if url not in unique][: min(3, detail_limit)] if web else []
    )
    extra = await asyncio.gather(
        *(read_discovered_room(client, url, ceiling) for url in extra_urls),
        return_exceptions=True,
    )
    admitted = [row for row in extra if isinstance(row, Lead)]
    if web is not None:
        web.report.update(
            detail_attempts=len(extra_urls),
            new_listings=len(admitted),
            detail_errors=sum(isinstance(row, Exception) for row in extra),
        )
    remaining = detail_limit - len(extra_urls)
    checked = []
    for offset in range(0, min(len(ordered), remaining), DETAIL_CONCURRENCY):
        batch = ordered[offset : min(offset + DETAIL_CONCURRENCY, remaining)]
        checked.extend(await asyncio.gather(*(check_detail(client, row) for row in batch)))
    # Preserve the card-only evidence for entries beyond the per-request detail budget.
    if area:
        admitted = [row for row in admitted if portal_area_evidenced(row, area)]
    candidates = [row for row in checked if row is not None] + ordered[len(checked) :] + admitted
    if area and url.path == "/tim-phong":
        candidates = [row for row in candidates if portal_area_evidenced(row, area)]
    return count, candidates


def portal_area_evidenced(row: Lead, area: str) -> bool:
    """A full-text hit from the local portal alone cannot establish geographic coverage."""
    return criterion_finding(row, "query.area", {"value": area}, None).status == "PASS"


async def anchor_city(client, anchor: str) -> str | None:
    places = await lookup_places(client, PlaceQuery(query=anchor))
    matches = [p for p in places if area_key((p.name or "").split("(", 1)[0]) == area_key(anchor)]
    if not matches or any(not p.city or p.country_code != "VN" for p in matches):
        return None
    cities = {area_key(p.city) for p in matches}
    return matches[0].city if len(cities) == 1 and "" not in cities else None


async def discover(
    ceiling: int | None,
    area: str | None = "",
    *,
    document: dict,
    on_source=None,
    engine=None,
    hooks=None,
    ablate=None,
) -> dict:
    from .research_runtime import configured_engine
    from .research_scheduler import scheduled_search

    selected = configured_engine() if engine is None else engine
    return await scheduled_search(ceiling, area, document, on_source, selected, hooks, ablate)
