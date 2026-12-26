"""Per-run HTTP reads for the experimental source trial. Never cache across users or jobs."""

import asyncio
import json
from time import monotonic

import httpx

from .research_web import publisher_url


class PublisherReads:
    def __init__(
        self, client: httpx.AsyncClient, *, discovery_budget: int, detail_budget: int, hooks=None
    ):
        self.hooks = hooks
        self.branch = None
        self.client = client
        self.remaining = {"discovery": discovery_budget, "detail": detail_budget}
        self.actions: list[dict] = []
        self.cache: dict[tuple, asyncio.Task] = {}

    async def get(self, url, **options):
        kind = "detail" if publisher_url(str(url)) else "discovery"
        return await self.request(kind, "GET", url, **options)

    async def post(self, url, *, headers, json):
        kind = (
            "detail" if json.get("params", {}).get("name") == "get_listing_details" else "discovery"
        )
        return await self.request(kind, "POST", url, headers=headers, json=json)

    async def request(self, kind, method, url, *, branch=None, **options):
        rpc = options.get("json", {}).get("params", {})
        if "params" in options:
            url = httpx.URL(url).copy_merge_params(options.pop("params"))
        url = str(url)
        key = method, url, json.dumps(options, sort_keys=True)
        if key in self.cache:
            return await self.cache[key]
        if self.remaining[kind] <= 0:
            raise httpx.RequestError("source trial read budget exhausted")
        self.remaining[kind] -= 1
        action = {
            "sequence": len(self.actions) + 1,
            "branch": branch or self.branch,
            # The action journal needs the endpoint, not a private query or coordinates.
            # The full URL remains part of the per-job cache key above.
            "url": url.partition("?")[0],
            "kind": kind,
            "operation": rpc.get("name") or method,
            "arguments": rpc.get("arguments", {}),
            "status": "UNAVAILABLE",
        }
        token = self.hooks.reserve(action) if self.hooks else None
        self.actions.append(action)

        async def fetch():
            start = monotonic()
            try:
                response = await self.client.request(method, url, **options)
                action["status"] = response.status_code
                return response
            finally:
                action["elapsed_ms"] = round(1000 * (monotonic() - start))
                if self.hooks:
                    self.hooks.complete(action, token)

        task = self.cache[key] = asyncio.create_task(fetch())
        try:
            response = await task
        except BaseException:
            self.cache.pop(key, None)
            raise
        if not response.is_success:
            self.cache.pop(key, None)
        return response
