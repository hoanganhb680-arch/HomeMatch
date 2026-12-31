"""Opt-in local web discovery. Search snippets never enter the listing reader."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from .research_hausto import property_url


def publisher_url(raw: object) -> str | None:
    """Only this publisher has a permitted public HTML reader. eno requires a catalogue ID."""
    if not isinstance(raw, str) or len(raw) > 2048:
        return None
    try:
        parts = urlsplit(raw)
    except ValueError:
        return None
    if (parts.scheme, parts.netloc) != ("https", "trohanoi.com") or parts.query:
        return None
    if not re.fullmatch(r"/ha-noi/[a-z0-9-]+/[a-z0-9-]+(?:\.[a-z0-9]+)?", parts.path):
        return None
    return f"https://trohanoi.com{parts.path}"


@dataclass
class WebDiscovery:
    report: dict
    urls: list[str]


async def discover_web(
    query: str,
    endpoint: str,
    transport: httpx.AsyncBaseTransport | None = None,
    *,
    reader=None,
    engines=("mwmbl",),
    federated=False,
) -> WebDiscovery:
    report = {
        "name": "SearXNG · " + ", ".join(engines) if federated else "SearXNG · Mwmbl",
        "query": query,
        "read": None,
        "hits": 0,
        "admitted": 0,
        "status": "UNAVAILABLE",
    }
    urls = []
    try:
        url = endpoint.rstrip("/") + "/search"
        params = {"q": query, "engines": ",".join(engines), "format": "json"}
        if reader:
            response = await reader.get(url, params=params)
        elif transport is not None:
            async with httpx.AsyncClient(
                timeout=5, transport=transport, follow_redirects=False, trust_env=False
            ) as client:
                response = await client.get(url, params=params)
        else:
            from .outbound_http import extract_host, safe_async_client

            host = extract_host(endpoint)
            trusted = (
                frozenset({host})
                if host and ("." not in host or host in {"localhost", "127.0.0.1"})
                else None
            )
            async with safe_async_client(
                timeout=5,
                allowed_hosts=frozenset({host}) if host else None,
                allow_loopback=host in {"localhost", "127.0.0.1"},
                trusted_internal_hosts=trusted,
            ) as client:
                response = await client.get(url, params=params)
        if response.status_code == 429:
            report["status"] = "RATE_LIMITED"
        else:
            response.raise_for_status()
            payload = response.json()
            results = payload["results"]
            if not isinstance(results, list) or not all(isinstance(hit, dict) for hit in results):
                raise ValueError("invalid result list")

            def permitted(raw):
                return publisher_url(raw) or (property_url(raw) if federated else None)

            urls = list(dict.fromkeys(url for hit in results if (url := permitted(hit.get("url")))))
            if federated:
                report["unsupported_hits"] = sum(not permitted(h.get("url")) for h in results)
            failures = bool(payload.get("unresponsive_engines"))
            status = (
                ("PARTIAL" if results else "UNAVAILABLE")
                if failures
                else ("OK" if results else "EMPTY")
            )
            report.update(status=status, hits=len(results), admitted=len(urls))
    except httpx.HTTPError:
        pass
    except (ValueError, KeyError, TypeError):
        report["status"] = "PARSE_ERROR"
    return WebDiscovery(report, urls)
