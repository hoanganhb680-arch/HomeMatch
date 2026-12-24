"""Read attributed, non-commercial local references from Cần Thơ Land."""

import asyncio
import json
import re
from datetime import UTC, datetime
from itertools import zip_longest
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup

from .listing_evidence import Lead, requested_types
from .publisher_locality import area_key, district_key
from .rent_evidence import monthly_verdict, normalize, read_prices

ORIGIN = "https://cantholand.net"
SOURCE = "Cần Thơ Land"
COPYRIGHT = "©2015 Copyright by Cần Thơ Land Corp."
CITY = "Cần Thơ"
USER_AGENT = "HomeMatch/1.0 (+https://github.com/hoanganhb680-arch/HomeMatch)"
RENTED = "/trang-thai/da-cho-thue/"
TYPE_PATHS = {
    "/loai-san-pham/phong-tro/": "ROOM",
    "/loai-san-pham/can-ho-chung-cu/": "APARTMENT",
    "/loai-san-pham/mini-house-can-tho/": "HOUSE",
    "/loai-san-pham/nha-nguyen-can/": "HOUSE",
}
CATALOG_PATHS = {"ROOM": "/phong-tro/", "APARTMENT": "/loai-san-pham/can-ho-chung-cu/"}
DETAIL_BUDGET = 8


def publisher_path(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.netloc == "cantholand.net" and not parts.query:
        return parts.path
    return ""


def catalogs_from_index(index: str, area: str, types: list[str]) -> list[str]:
    entries = re.findall(r"^- \[([^\]]+)\]\((https://[^\s)]+)\)", index, re.MULTILINE)
    available = {publisher_path(url): url for _, url in entries}
    if not available:
        raise ValueError("Missing Cần Thơ Land reference directory")
    if area_key(area) == area_key(CITY):
        return [
            available[path]
            for kind, path in CATALOG_PATHS.items()
            if path in available and (not types or kind in types)
        ]
    key = "-" + area_key(area) + "-"
    matches = [
        url
        for label, url in entries
        if key in ("-" + area_key(label) + "-") and publisher_path(url)
    ]
    return matches if len(matches) == 1 else []


def catalog_from_index(index: str, area: str, types: list[str]) -> str | None:
    matches = catalogs_from_index(index, area, types)
    return matches[0] if len(matches) == 1 else None


def rented(page) -> bool:
    return bool(
        page.select_one(".ctl-rented-note")
        or any(publisher_path(a["href"]) == RENTED for a in page.select("a.label-status[href]"))
    )


def card_price(raw: str) -> int | None:
    prices = read_prices(raw)
    if len(prices) == 1 and prices[0].lower == prices[0].upper and prices[0].lower > 0:
        return prices[0].lower
    return None


def public_price_quote(description, rent: int) -> str | None:
    # This publisher exposes rent as a labeled line in the detail section.
    # Other lines describe deposits, utilities and terms for the same listing.
    quotes = [
        line.partition(":")[2].strip()
        for line in description.get_text("\n", strip=True).splitlines()
        if normalize(line.partition(":")[0]) == "giá thuê" and ":" in line
    ]
    if not quotes:
        return None
    for quote in quotes:
        normalized = re.sub(
            r"(?<!\w)(\d{1,3}) triệu (\d{3})(?!\d)",
            lambda m: f"{int(m[1]) * 1_000_000 + int(m[2]) * 1_000} VND",
            normalize(quote),
        )
        if monthly_verdict(normalized, rent) != "VERIFIED":
            return None
    return quotes[0][:100]


def listing_detail(html: str, card: Lead, *, structured_only=False) -> Lead | None:
    page = BeautifulSoup(html, "html.parser")
    heading = page.select_one(".page-title-wrap")
    description = page.select_one(".description-content")
    if not heading or not description or rented(heading) or rented(description):
        return None
    records = []
    for node in page.select('script[type="application/ld+json"]'):
        try:
            item = json.loads(node.get_text())
        except ValueError:
            continue
        if (
            isinstance(item, dict)
            and item.get("@type") == "RealEstateListing"
            and item.get("url") == card.url
        ):
            records.append(item)
    if len(records) != 1:
        return None
    address = records[0].get("address")
    if not isinstance(address, dict):
        return None
    street = address.get("streetAddress")
    city = address.get("addressCountry")
    district = address.get("addressRegion")
    if (
        not isinstance(street, str)
        or not isinstance(city, str)
        or not isinstance(district, str)
        or area_key(city) != area_key(CITY)
        or area_key(street.split(",")[-1]) != area_key(city)
        or not district_key(district)
    ):
        return None
    kinds = {
        TYPE_PATHS[path]
        for a in heading.select("a[href]")
        if (path := publisher_path(a["href"])) in TYPE_PATHS
    }
    price = heading.select_one(".item-price")
    quote = (
        public_price_quote(description, card.rent_vnd)
        if not structured_only
        and price
        and card_price(price.get_text(" ", strip=True)) == card.rent_vnd
        and monthly_verdict(card.title, card.rent_vnd, structured_monthly=True) == "VERIFIED"
        else None
    )
    # Generic JSON-LD on this site includes invalid currency/area units. The
    # human-facing VND card and monthly rent field are separate evidence.
    return card.model_copy(
        update={
            "evidence": "MONTHLY_MENTION" if quote else "UNCERTAIN_DETAIL",
            "detail_price_quote": quote,
            "price_locator": "Giá thuê · chi tiết tin",
            "observed_at": datetime.now(UTC),
            "published_region": city,
            "published_district": district,
            "street_address": street,
            "published_property_type": next(iter(kinds)) if len(kinds) == 1 else None,
            "property_type_locator": "Cần Thơ Land · loại sản phẩm" if len(kinds) == 1 else None,
        }
    )


async def read_cantho_land(
    reads, ceiling: int | None, area: str, document: dict, *, structured_only=False
):
    async def read(kind, url):
        response = await reads.request(
            kind, "GET", url, branch=SOURCE, headers={"User-Agent": USER_AGENT}
        )
        response.raise_for_status()
        return response.text

    index = await read("discovery", ORIGIN + "/llms.txt")
    urls = catalogs_from_index(index, area, requested_types(document))
    groups = []
    for url in urls:
        catalog = BeautifulSoup(await read("discovery", url), "html.parser")
        listings = catalog.select_one("#properties_module_section")
        if not listings:
            raise ValueError("Missing Cần Thơ Land catalog listing section")
        groups.append(listings.select(".item-wrap"))
    cards = {}
    listed = set()
    for node in (n for group in zip_longest(*groups) for n in group if n is not None):
        link = node.select_one(".item-title a[href]")
        if not link:
            continue
        url = link["href"]
        match = re.fullmatch(r"/san-pham/[a-z0-9-]+-(\d+)/", publisher_path(url))
        if not match:
            continue
        code = match[1]
        listed.add(code)
        price = node.select_one(".item-price")
        quote = price.get_text(" ", strip=True) if price else ""
        value = card_price(quote)
        if rented(node) or value is None or (ceiling is not None and value > ceiling):
            continue
        cards.setdefault(
            code,
            Lead(
                title=link.get_text(" ", strip=True),
                url=url,
                price_quote=quote,
                rent_vnd=value,
                source=SOURCE,
                attribution=COPYRIGHT,
                publication_id=code,
            ),
        )

    async def detail(card):
        try:
            return listing_detail(
                await read("detail", card.url), card, structured_only=structured_only
            )
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (404, 410):
                return None
            raise

    candidates = list(cards.values())[:DETAIL_BUDGET]
    results = await asyncio.gather(*(detail(card) for card in candidates), return_exceptions=True)
    rows = [row for row in results if isinstance(row, Lead)]
    if not rows:
        for row in results:
            if isinstance(row, Exception):
                raise row
    return len(listed), rows
