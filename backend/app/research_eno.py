"""Read the structured Hanoi rental catalogue through eno.vn's public MCP adapter."""

import asyncio
from typing import Literal

import httpx
from pydantic import BaseModel, Field, HttpUrl, StrictInt, ValidationError

from .listing_evidence import Lead, lead_order, price_observation, publication_date
from .rent_evidence import supports_bounds

ENO = "https://eno.vn/api/mcp/search"


class EnoRoom(BaseModel):
    id: str | None = None
    title: str = Field(min_length=1)
    url: HttpUrl
    price: StrictInt = Field(gt=0)
    subcategory: Literal["room-rental"]
    listing_type: Literal["rent"]
    price_unit: Literal["VND/month"]


async def eno_read(client: httpx.AsyncClient, name: str, arguments: dict):
    response = await client.post(
        ENO,
        headers={"Accept": "application/json, text/event-stream"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    response.raise_for_status()
    return response.json()["result"]["structuredContent"]


async def eno_detail(client: httpx.AsyncClient, listing_id: str, lead: Lead) -> Lead | None:
    try:
        raw = (await eno_read(client, "get_listing_details", {"id": listing_id}))["listing"]
        if not isinstance(raw, dict) or raw.get("id") != listing_id or raw.get("url") != lead.url:
            return lead
        if raw.get("status") != "active":
            return None if raw.get("status") else lead
        detail = EnoRoom.model_validate(raw)
        if detail.price != lead.rent_vnd or not supports_bounds(
            f"{detail.title}. {lead.price_quote}", lead.price_quote, detail.price, detail.price
        ):
            return lead.model_copy(update={"evidence": "UNCERTAIN_DETAIL"})
        body = raw.get("description")
        observation = price_observation(body, detail.price) if isinstance(body, str) else {}
        return lead.model_copy(
            update={**observation, "posted_on": publication_date(raw.get("posted_at"))}
        )
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return lead


async def read_eno(
    client: httpx.AsyncClient, ceiling: int | None, area: str = "", *, detail_limit: int = 5
):
    listings = (
        await eno_read(
            client,
            "search_listings",
            {
                "category": "rentals",
                "subcategory": "room-rental",
                "type": "rent",
                "province": "Ha Noi",
                **({"q": area} if area else {}),
                **({"price_max": ceiling} if ceiling is not None else {}),
                "limit": 20,
            },
        )
    )["listings"]
    if not isinstance(listings, list):
        raise TypeError("Invalid eno.vn listing collection")
    leads = {}
    ids = {}
    for raw in listings:
        try:
            row = EnoRoom.model_validate(raw)
        except ValidationError:
            continue
        url = str(row.url)
        if not url.startswith("https://eno.vn/listings/") or (
            ceiling is not None and row.price > ceiling
        ):
            continue
        quote = f"{row.price} VND/month"
        if supports_bounds(f"{row.title}. {quote}", quote, row.price, row.price):
            leads[url] = Lead(
                title=row.title,
                url=url,
                price_quote=quote,
                rent_vnd=row.price,
                source="eno.vn",
                posted_on=publication_date(raw.get("posted_at")),
            )
            if row.id:
                ids[url] = row.id
    candidates = sorted((leads[url] for url in ids), key=lead_order)[:detail_limit]
    details = await asyncio.gather(*(eno_detail(client, ids[row.url], row) for row in candidates))
    for row, detail in zip(candidates, details, strict=True):
        if detail is None:
            del leads[row.url]
        else:
            leads[row.url] = detail
    return len(listings), list(leads.values())
