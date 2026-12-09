"""Discover attributed Hanoi rental leads within the per-source read budgets."""

import asyncio
import json
import re
import unicodedata
from collections import Counter, deque
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from itertools import groupby
from urllib.parse import urldefrag, urlsplit

import httpx
from bs4 import BeautifulSoup
from pydantic import Field

from .domain import FIELD_POLICIES, InputModel, Versions
from .listing_evidence import (
    CriterionGap,
    Lead,
    hard_floor_area,
    lead_order,
    price_observation,
    publication_date,
    published_floor_area,
)
from .rent_evidence import normalize, read_prices, supports_bounds
from .research_eno import read_eno

CAMPUS_PAGE = "https://trohanoi.com/gan-ptit-ha-dong"
PORTAL = "https://trohanoi.com"
DETAIL_CONCURRENCY = 5
DETAIL_BUDGET = 15


class PilotRequest(InputModel):
    max_rent_vnd: int = Field(strict=True, gt=0, le=1_000_000_000)
    expected_versions: Versions | None = None


class HanoiSearchRequest(PilotRequest):
    max_rent_vnd: int | None = Field(default=None, strict=True, gt=0, le=1_000_000_000)
    area: str = Field(default="", max_length=160)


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


async def check_detail(client: httpx.AsyncClient, row: Lead) -> Lead | None:
    try:
        res = await client.get(row.url)
        if res.status_code in (404, 410):
            return None
        res.raise_for_status()
        page = BeautifulSoup(res.text, "html.parser")
        subject = listing_subject(page, row.url)
        offer = subject.get("offers", {})
        if not isinstance(offer, dict):
            return row.model_copy(update={"evidence": "UNCERTAIN_DETAIL"})
        availability = str(offer.get("availability", "")).rstrip("/").rsplit("/", 1)[-1]
        if availability in ("SoldOut", "OutOfStock", "Discontinued"):
            return None
        about = subject.get("about")
        address = about.get("address") if isinstance(about, dict) else None
        street = address.get("streetAddress") if isinstance(address, dict) else None
        is_facebook = any(
            normalize(label.get_text()) == "facebook"
            for label in page.select(".detail-source strong")
        )
        description = page.select_one("p.detail-copy")
        body = description.get_text(" ", strip=True) if description else ""
        observation = price_observation(body, row.rent_vnd)
        if contradicts_rent(offer, row.rent_vnd):
            observation = {"evidence": "UNCERTAIN_DETAIL", "detail_price_quote": None}
        return row.model_copy(
            update={
                "publisher_origin": "Facebook" if is_facebook else None,
                **observation,
                "posted_on": publication_date(subject.get("datePosted")) or row.posted_on,
                "street_address": street if isinstance(street, str) else None,
                "floor_area_m2": published_floor_area(subject, row.title),
            }
        )
    except httpx.HTTPError:
        pass
    return row


def campus_leads(html: str, ceiling: int | None) -> tuple[int, list[Lead]]:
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
        if len(prices) != 1 or not prices[0].monthly or prices[0].lower != prices[0].upper:
            continue
        rent = prices[0].lower
        if (
            rent
            and (ceiling is None or rent <= ceiling)
            and supports_bounds(f"{title}. {quote}", quote, rent, rent)
        ):
            leads.append(
                Lead(
                    title=title,
                    url=urldefrag("https://trohanoi.com" + href).url,
                    price_quote=quote,
                    rent_vnd=rent,
                    source="Trọ Hà Nội",
                    posted_on=publication_date(posted.get("datetime")) if posted else None,
                )
            )
    return len(cards), leads


def area_key(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold().replace("đ", "d"))
    return "-".join(
        re.findall("[a-z0-9]+", "".join(c for c in folded if not unicodedata.combining(c)))
    )


async def hanoi_page(client: httpx.AsyncClient, area: str) -> httpx.URL:
    if not area:
        return httpx.URL(PORTAL + "/ha-noi")
    key = area_key(area)
    try:
        directory = await client.get(PORTAL + "/khu-vuc")
        directory.raise_for_status()
        for link in BeautifulSoup(directory.text, "html.parser").select("main a[href]"):
            path = link.get("href")
            if path in (f"/ha-noi/{key}", f"/gan-{key}") and key:
                return httpx.URL(PORTAL + path)
    except httpx.HTTPError:
        pass
    return httpx.URL(PORTAL + "/tim-phong", params={"province": "ha-noi", "q": area})


def portal_district(row: Lead) -> str:
    path = urlsplit(row.url).path.split("/")
    return path[2] if row.source == "Trọ Hà Nội" and len(path) >= 4 else ""


def across_districts(rows: list[Lead]) -> list[Lead]:
    groups: dict[str, deque] = {}
    for row in rows:
        groups.setdefault(portal_district(row), deque()).append(row)
    queue = deque(groups.values())
    result = []
    while queue:
        group = queue.popleft()
        result.append(group.popleft())
        if group:
            queue.append(group)
    return result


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
):
    url = await hanoi_page(client, area) if area is not None else httpx.URL(CAMPUS_PAGE)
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
    checked = []
    for offset in range(0, min(len(ordered), DETAIL_BUDGET), DETAIL_CONCURRENCY):
        batch = ordered[offset : min(offset + DETAIL_CONCURRENCY, DETAIL_BUDGET)]
        checked.extend(await asyncio.gather(*(check_detail(client, row) for row in batch)))
    # Preserve the card-only evidence for entries beyond the per-request detail budget.
    return count, [row for row in checked if row is not None] + ordered[len(checked) :]


def assess_leads(rows, document: dict, area: str | None) -> list[Lead]:
    requests = {
        key: item
        for key, item in document["items"].items()
        if item.get("state") == "KNOWN" and key != "priorities"
    }
    # A form query may supply a location independently of the saved profile.
    location = area if area is not None else "PTIT Hà Đông"
    if (
        location
        and area_key(location) != "ha-noi"
        and all(
            area_key(str(requests.get(key, {}).get("value", ""))) != area_key(location)
            for key in ("location.area", "location.anchor")
        )
    ):
        requests["query.area"] = {"value": location, "strength": None}
    cost_scope = requests.get("budget.cost_scope", {}).get("value")
    assessed = []
    for row in rows:
        gaps = [
            gap
            for key, item in requests.items()
            if (gap := criterion_gap(row, key, item, cost_scope)) is not None
        ]
        assessed.append(row.model_copy(update={"criteria_gaps": gaps}))
    return assessed


def criterion_gap(row: Lead, key: str, item: dict, cost_scope: str | None) -> CriterionGap | None:
    wanted = item["value"]
    status = "UNKNOWN"
    reason = None
    observed = None
    if key in ("query.area", "location.area"):
        parts = {area_key(part) for part in (row.street_address or "").split(",") if part.strip()}
        if area_key(wanted) in parts:
            return None
    elif key in ("floor_area.min", "floor_area.target") and row.floor_area_m2 is not None:
        observed = row.floor_area_m2
        if observed == wanted or (key == "floor_area.min" and observed >= wanted):
            return None
        status = "DIFFERS" if key == "floor_area.min" else "OTHER_VALUE"
    elif key in ("budget.max", "budget.target", "budget.cost_scope"):
        if cost_scope != "RENT_ONLY":
            reason = "TOTAL_COST" if cost_scope == "TOTAL_COST" else "COST_SCOPE"
        elif row.evidence == "MONTHLY_MENTION":
            observed = row.rent_vnd
            if (
                key == "budget.cost_scope"
                or observed == wanted
                or (key == "budget.max" and observed <= wanted)
            ):
                return None
            status = "DIFFERS" if key == "budget.max" else "OTHER_VALUE"
    field = "location.area" if key == "query.area" else key
    return CriterionGap(
        field=key,
        label=FIELD_POLICIES[field].label,
        value=wanted,
        strength=item.get("strength"),
        status=status,
        reason=reason,
        observed=observed,
    )


def shortlists(rows, *, citywide: bool, min_m2: float | None) -> tuple[list[Lead], list[Lead]]:
    def evidence_tier(row):
        return (
            sum(g.strength == "HARD" for g in row.criteria_gaps),
            min_m2 is not None and row.floor_area_m2 is None,
            len(row.criteria_gaps),
        )

    ordered = sorted(
        (
            row
            for row in rows
            if (min_m2 is None or row.floor_area_m2 is None or row.floor_area_m2 >= min_m2)
            and not any(g.strength == "HARD" and g.status == "DIFFERS" for g in row.criteria_gaps)
        ),
        key=lambda row: (evidence_tier(row), lead_order(row)),
    )
    shortlist = [row for row in ordered if row.evidence == "MONTHLY_MENTION"]
    if citywide:
        shortlist = [
            row
            for _, tier in groupby(shortlist, evidence_tier)
            for row in across_districts(list(tier))
        ]
    return shortlist[:5], [row for row in ordered if row.evidence != "MONTHLY_MENTION"][:5]


async def discover(ceiling: int | None, area: str | None = "", *, document: dict) -> dict:
    if area is not None and area_key(area) == "ha-noi":
        area = ""
    portal_pages: list[str] = []
    async with httpx.AsyncClient(timeout=6) as client:
        reads = await asyncio.gather(
            read_campus(client, ceiling, area, portal_pages),
            read_eno(client, ceiling, area if area is not None else "Hà Đông"),
            return_exceptions=True,
        )
    leads = {}
    sources = []
    for name, read in zip(("Trọ Hà Nội", "eno.vn"), reads, strict=True):
        if isinstance(read, BaseException):
            sources.append({"name": name, "status": "UNAVAILABLE", "read": None})
            continue
        count, rows = read
        sources.append({"name": name, "status": "OK", "read": count})
        for row in rows:
            leads[row.url] = row
    min_m2 = hard_floor_area(document)
    assessed = assess_leads(leads.values(), document, area)
    shortlist, uncertain = shortlists(assessed, citywide=area == "", min_m2=min_m2)
    return {
        "checked_at": datetime.now(UTC),
        "sources": sources,
        "max_rent_vnd": ceiling,
        "area": area if area is not None else "PTIT Hà Đông",
        "portal_pages": portal_pages,
        "leads": shortlist,
        "uncertain": uncertain,
        "min_floor_area_m2": min_m2,
        "unverified_conditions": list(
            dict.fromkeys(
                note["text"]
                for note in document["unresolved_notes"]
                if note.get("state") != "RESOLVED"
            )
        ),
    }
