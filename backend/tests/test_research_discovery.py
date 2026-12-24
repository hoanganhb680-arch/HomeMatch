import json

import httpx
import pytest

from app.research_web import discover_web, publisher_url


@pytest.mark.parametrize(
    "url",
    [
        "https://facebook.com/groups/community/posts/123",
        "https://trohanoi.com.example/ha-noi/quan/tin",
        "https://eno.vn/listings/item",
        "https://trohanoi.com/ha-noi/quan/../admin",
        "https://trohanoi.com/ha-noi/quan/%2Fadmin",
        "https://trohanoi.com/ha-noi/cau-giay",
    ],
)
def test_web_hit_needs_a_permitted_detail_reader(url):
    assert publisher_url(url) is None


async def search(payload, status=200):
    return await discover_web(
        "public locality",
        "http://localhost:8080",
        httpx.MockTransport(
            lambda req: httpx.Response(status, content=json.dumps(payload).encode())
        ),
    )


@pytest.mark.asyncio
async def test_hits_are_locators_only_and_deduplicate_fragments():
    url = "https://trohanoi.com/ha-noi/quan/tin"
    result = await search(
        {
            "results": [
                {"url": url + "#room", "content": "false claim"},
                {"url": url},
                {"url": "https://other.example/item"},
            ],
            "unresponsive_engines": [],
        }
    )
    assert result.urls == [url]
    assert result.report["hits"] == 3
    assert result.report["admitted"] == 1
    assert "false claim" not in str(result)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload,status,expected",
    [
        ({"results": [], "unresponsive_engines": []}, 200, "EMPTY"),
        ({"results": [], "unresponsive_engines": [["mwmbl", "timeout"]]}, 200, "UNAVAILABLE"),
        ({"results": "oops"}, 200, "PARSE_ERROR"),
        ({}, 429, "RATE_LIMITED"),
    ],
)
async def test_web_empty_failure_and_rate_limit_are_distinct(payload, status, expected):
    assert (await search(payload, status)).report["status"] == expected


@pytest.mark.asyncio
async def test_web_read_requires_same_listing_and_consistent_price():
    from app.research_pilot import assess_leads, read_discovered_room

    url = "https://trohanoi.com/ha-noi/area/room.abc"
    subject = {
        "@type": "RealEstateListing",
        "url": url,
        "name": "Room",
        "offers": {"priceCurrency": "VND", "price": 3000000, "availability": "InStock"},
        "about": {
            "@type": "Room",
            "amenityFeature": [
                {"@type": "LocationFeatureSpecification", "name": "Điều hòa", "value": b}
                for b in (True, False)
            ],
        },
    }

    def fetch(req):
        return httpx.Response(
            200,
            text=f'<script type="application/ld+json">{json.dumps(subject)}</script>'
            '<p class="detail-copy">3 triệu/tháng.</p>',
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
        room = await read_discovered_room(client, url, 4000000)
        assert room and room.observed_at and room.discovered_via
        items = {
            "budget.max": {
                "value": 4000000,
                "state": "KNOWN",
                "strength": "HARD",
                "cost_scope": "RENT_ONLY",
            },
            "amenities.air_conditioning": {"value": True, "state": "KNOWN", "strength": "HARD"},
        }
        (assessed,) = assess_leads([room], {"items": items}, "")
        rent, amenity = assessed.criteria_findings
        assert (rent.status, rent.observed, rent.excerpt) == ("PASS", 3000000, "3 triệu/tháng")
        assert amenity.status == "CONFLICT" and assessed.criteria_gaps[0].reason == "CONFLICT"
        subject["name"] = "Room 8 triệu/tháng"
        assert await read_discovered_room(client, url, 4000000) is None
        subject.update(name="Room", url=url + "2")
        assert await read_discovered_room(client, url, 4000000) is None


@pytest.mark.asyncio
async def test_concurrent_discoveries_share_one_read_and_failed_reads_spend_budget():
    import asyncio

    from app.research_reads import PublisherReads

    sent = []

    async def respond(req):
        await asyncio.sleep(0)
        sent.append(req.url.path)
        return httpx.Response(503 if req.url.path.endswith("/down") else 200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        reads = PublisherReads(client, detail_budget=2, discovery_budget=0)
        url = "https://trohanoi.com/ha-noi/area/room"
        first, again = await asyncio.gather(reads.get(url), reads.get(url))
        assert first.status_code == again.status_code == 200
        down = url.replace("/room", "/down")
        assert (await reads.get(down)).status_code == 503
        with pytest.raises(httpx.RequestError, match="budget"):
            await reads.get(down)
        assert sent == ["/ha-noi/area/room", "/ha-noi/area/down"]
        assert [a["status"] for a in reads.actions] == [200, 503]
