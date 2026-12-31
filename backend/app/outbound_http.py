"""SSRF & DNS Rebinding protection for outbound backend HTTP clients (OWASP A01:2025 / CWE-918)."""

from __future__ import annotations

import ipaddress
import logging
import socket
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger("homematch.outbound_http")

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_DEFAULT_PORTS = {"http": 80, "https": 443}


class SSRFBlockedError(httpx.RequestError):
    """Raised whenever an outbound request violates SSRF, IP, or allowlist policy."""


@dataclass(frozen=True)
class ResolvedTarget:
    url: str
    scheme: str
    host: str
    port: int
    pinned_ip: str


def _unwrap_ip(raw_ip: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    parsed = ipaddress.ip_address(raw_ip.split("%", 1)[0])
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped is not None:
        return parsed.ipv4_mapped
    return parsed


def is_blocked_ip(raw_ip: str, *, allow_loopback: bool = False) -> bool:
    """Return True if the IP is internal, loopback, link-local/metadata, multicast, or reserved."""
    try:
        ip = _unwrap_ip(raw_ip)
    except ValueError:
        return True
    if ip.is_loopback:
        return not allow_loopback
    if ip.is_private or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return True
    return bool(isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET)


def _host_allowed(host: str, allowed_hosts: frozenset[str] | None) -> bool:
    if allowed_hosts is None:
        return True
    normalized = host.rstrip(".").casefold()
    return normalized in {entry.rstrip(".").casefold() for entry in allowed_hosts}


def validate_outbound_url(
    raw_url: str,
    *,
    allowed_hosts: frozenset[str] | None = None,
    allow_loopback: bool = False,
    trusted_internal_hosts: frozenset[str] | None = None,
    resolver: Callable = socket.getaddrinfo,
) -> ResolvedTarget:
    """Validate URL scheme/credentials/host and resolve DNS to reject internal or rebound IPs."""
    if not isinstance(raw_url, str) or not raw_url.strip() or len(raw_url) > 4096:
        raise SSRFBlockedError("Invalid outbound URL.")
    if any(ch in raw_url for ch in ("\x00", "\r", "\n")):
        raise SSRFBlockedError("Outbound URL contains control characters.")

    parts = urlsplit(raw_url)
    scheme = parts.scheme.casefold()
    if scheme not in _DEFAULT_PORTS:
        raise SSRFBlockedError(f"Unsupported outbound scheme: {scheme or 'missing'}")
    if parts.username is not None or parts.password is not None:
        raise SSRFBlockedError("Outbound URL must not embed credentials.")
    host = (parts.hostname or "").strip().casefold()
    if not host:
        raise SSRFBlockedError("Outbound URL missing hostname.")
    try:
        port = parts.port or _DEFAULT_PORTS[scheme]
    except ValueError as exc:
        raise SSRFBlockedError("Invalid outbound port.") from exc

    if not _host_allowed(host, allowed_hosts):
        raise SSRFBlockedError(f"Host {host!r} is not in the outbound allowlist.")

    trusted_internal = bool(trusted_internal_hosts and _host_allowed(host, trusted_internal_hosts))

    try:
        infos = resolver(host, port, socket.SOCK_STREAM)
    except OSError as exc:
        raise SSRFBlockedError(f"Unable to resolve outbound host {host!r}.") from exc

    resolved_ips: list[str] = []
    for item in infos:
        sockaddr = item[4]
        ip_str = sockaddr[0]
        if not trusted_internal and is_blocked_ip(ip_str, allow_loopback=allow_loopback):
            raise SSRFBlockedError(f"Blocked internal/private IP {ip_str} for host {host!r}.")
        if ip_str not in resolved_ips:
            resolved_ips.append(ip_str)

    if not resolved_ips:
        raise SSRFBlockedError(f"No IP addresses resolved for host {host!r}.")

    return ResolvedTarget(
        url=raw_url,
        scheme=scheme,
        host=host,
        port=port,
        pinned_ip=resolved_ips[0],
    )


def _pin_request_url(request: httpx.Request, target: ResolvedTarget) -> httpx.Request:
    """Rewrite socket destination to the validated IP while preserving Host header and TLS SNI."""
    pinned_host = f"[{target.pinned_ip}]" if ":" in target.pinned_ip else target.pinned_ip
    pinned_url = request.url.copy_with(host=pinned_host)
    headers = dict(request.headers)
    default_port = _DEFAULT_PORTS[target.scheme]
    host_header = target.host if target.port == default_port else f"{target.host}:{target.port}"
    headers["host"] = host_header
    extensions = dict(request.extensions)
    if target.scheme == "https":
        extensions["sni_hostname"] = target.host.encode("ascii")
    return httpx.Request(
        method=request.method,
        url=pinned_url,
        headers=headers,
        stream=request.stream,
        extensions=extensions,
    )


class SafeOutboundTransport(httpx.AsyncBaseTransport):
    """Async httpx transport enforcing DNS validation, IP pinning, and optional audit callbacks."""

    def __init__(
        self,
        *,
        inner: httpx.AsyncBaseTransport | None = None,
        allowed_hosts: frozenset[str] | None = None,
        allow_loopback: bool = False,
        trusted_internal_hosts: frozenset[str] | None = None,
        resolver: Callable = socket.getaddrinfo,
        audit_hook: Callable[[dict], None] | None = None,
    ):
        self._inner = inner or httpx.AsyncHTTPTransport(retries=0)
        self._allowed_hosts = allowed_hosts
        self._allow_loopback = allow_loopback
        self._trusted_internal_hosts = trusted_internal_hosts
        self._resolver = resolver
        self._audit_hook = audit_hook

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        raw_url = str(request.url)
        try:
            target = validate_outbound_url(
                raw_url,
                allowed_hosts=self._allowed_hosts,
                allow_loopback=self._allow_loopback,
                trusted_internal_hosts=self._trusted_internal_hosts,
                resolver=self._resolver,
            )
        except SSRFBlockedError as exc:
            host = (request.url.host or "").casefold()
            logger.warning("SSRF guard blocked outbound request to host=%s: %s", host, exc)
            if self._audit_hook is not None:
                self._audit_hook({"host": host, "reason": str(exc)})
            raise
        pinned = _pin_request_url(request, target)
        return await self._inner.handle_async_request(pinned)

    async def aclose(self) -> None:
        await self._inner.aclose()


def extract_host(url: str | None) -> str | None:
    if not url:
        return None
    try:
        host = urlsplit(url.strip()).hostname
    except ValueError:
        return None
    return host.casefold() if host else None


def safe_async_client(
    *,
    timeout: float = 10.0,
    headers: dict[str, str] | None = None,
    allowed_hosts: frozenset[str] | None = None,
    allow_loopback: bool = False,
    trusted_internal_hosts: frozenset[str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    audit_hook: Callable[[dict], None] | None = None,
) -> httpx.AsyncClient:
    """Create an httpx.AsyncClient with follow_redirects=False, trust_env=False, and SSRF guard."""
    effective_transport = transport or SafeOutboundTransport(
        allowed_hosts=allowed_hosts,
        allow_loopback=allow_loopback,
        trusted_internal_hosts=trusted_internal_hosts,
        audit_hook=audit_hook,
    )
    return httpx.AsyncClient(
        timeout=timeout,
        headers=headers,
        transport=effective_transport,
        follow_redirects=False,
        trust_env=False,
    )
