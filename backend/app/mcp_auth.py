"""MCP 2026-07-28 OAuth 2.1 + PKCE + RFC 9728/8707 Resource Indicators + NHI Scope Authority."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any

import jwt

from .agents.state import NHI_SCOPES, AgentNHI

MCP_PROTOCOL_VERSION = "2026-07-28"
ALL_MCP_SCOPES: tuple[str, ...] = tuple(
    sorted(set().union(*NHI_SCOPES.values()) | {"profile:read", "catalog:read"})
)


class McpAuthError(Exception):
    def __init__(self, status_code: int, code: str, detail: str, *, www_authenticate: str = ""):
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.www_authenticate = www_authenticate


@dataclass(frozen=True)
class VerifiedMcpPrincipal:
    nhi: str
    scopes: frozenset[str]
    resource: str
    owner_id: str
    search_id: str
    run_id: str | None = None
    op_id: str | None = None


def pkce_s256_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def verify_pkce_s256(code_verifier: str, code_challenge: str) -> bool:
    if not code_verifier or len(code_verifier) < 43 or len(code_verifier) > 128:
        return False
    expected = pkce_s256_challenge(code_verifier)
    return hmac.compare_digest(expected, code_challenge)


def protected_resource_metadata(
    origin: str, *, resource_path: str = "/api/mcp/v2"
) -> dict[str, Any]:
    """RFC 9728 Protected Resource Metadata for MCP 2026-07-28 discovery."""
    base = origin.rstrip("/")
    return {
        "resource": f"{base}{resource_path}",
        "authorization_servers": [f"{base}/api/v1/oauth"],
        "scopes_supported": list(ALL_MCP_SCOPES),
        "bearer_methods_supported": ["header"],
        "pkce_code_challenge_methods_supported": ["S256"],
        "mcp_protocol_version": MCP_PROTOCOL_VERSION,
    }


def www_authenticate_challenge(
    origin: str, *, error: str = "invalid_token", scope: str | None = None
) -> str:
    """RFC 6750 + RFC 9728 WWW-Authenticate header pointing clients to resource metadata."""
    meta_url = f"{origin.rstrip('/')}/.well-known/oauth-protected-resource"
    parts = [
        f'Bearer resource_metadata="{meta_url}"',
        f'error="{error}"',
    ]
    if scope:
        parts.append(f'scope="{scope}"')
    return ", ".join(parts)


class McpOAuth2Authority:
    """Short-lived OAuth 2.1 + RFC 8707 + PKCE token issuer/verifier scoped per agent NHI."""

    issuer = "homematch-oauth2"

    def __init__(self, secret_key: bytes, *, origin: str = "http://localhost:3030"):
        self._key = hashlib.sha256(b"homematch-mcp-oauth2:" + secret_key).digest()
        self.origin = origin.rstrip("/")
        self.resource_uri = f"{self.origin}/api/mcp/v2"
        self._lock = threading.Lock()
        self._auth_codes: dict[str, dict[str, Any]] = {}
        self._revoked_jtis: dict[str, float] = {}
        self._revoked_owners_before: dict[str, float] = {}

    def www_authenticate_header(self, *, error: str | None = None, scope: str | None = None) -> str:
        return www_authenticate_challenge(self.origin, error=error, scope=scope)

    def revoke_jti(self, jti: str, *, ttl_seconds: float = 600.0) -> None:
        """Immediately revoke a specific issued bearer token JTI (S-E-A Authority revocation)."""
        if not jti:
            return
        with self._lock:
            self._revoked_jtis[jti] = time.time() + max(60.0, float(ttl_seconds))

    def revoke_token(self, token: str) -> bool:
        """Revoke an issued bearer JWT immediately by extracting and denylisting its JTI."""
        try:
            claims = jwt.decode(
                token,
                self._key,
                algorithms=["HS256"],
                options={"verify_aud": False, "verify_exp": False},
            )
        except jwt.PyJWTError:
            return False
        jti = str(claims.get("jti") or "")
        if not jti:
            return False
        self.revoke_jti(jti)
        return True

    def revoke_owner_tokens(self, owner_id: str) -> None:
        """Invalidate all tokens issued for `owner_id` up to now (mid-task parent revocation)."""
        with self._lock:
            self._revoked_owners_before[owner_id] = time.time()

    def issue_nhi_token(
        self,
        *,
        nhi: AgentNHI,
        scopes: list[str] | set[str] | frozenset[str],
        owner_id: str,
        search_id: str,
        resource: str | None = None,
        run_id: str | None = None,
        op_id: str | None = None,
        ttl_seconds: int = 60,
    ) -> str:
        allowed = NHI_SCOPES.get(nhi)
        if allowed is None:
            raise McpAuthError(403, "UNKNOWN_NHI", f"Unknown agent identity: {nhi}")
        requested = frozenset(scopes)
        if not requested.issubset(allowed):
            denied = sorted(requested - allowed)
            raise McpAuthError(
                403,
                "INSUFFICIENT_NHI_POLICY",
                f"NHI {nhi} is forbidden from scopes: {', '.join(denied)}",
                www_authenticate=www_authenticate_challenge(
                    self.origin, error="insufficient_scope", scope=" ".join(denied)
                ),
            )
        now = int(time.time())
        aud = resource or self.resource_uri
        payload = {
            "iss": self.issuer,
            "sub": nhi,
            "aud": aud,
            "iat": now,
            "exp": now + max(5, min(ttl_seconds, 600)),
            "jti": secrets.token_hex(16),
            "scope": " ".join(sorted(requested)),
            "act": {
                "owner_id": owner_id,
                "search_id": search_id,
                "run_id": run_id,
                "op_id": op_id,
            },
        }
        return jwt.encode(payload, self._key, algorithm="HS256")

    def issue_authorization_code(
        self,
        *,
        client_id: str,
        nhi: AgentNHI,
        scopes: list[str],
        code_challenge: str,
        resource: str,
        owner_id: str,
        search_id: str,
        ttl_seconds: int = 120,
    ) -> str:
        allowed = NHI_SCOPES.get(nhi, frozenset())
        if not frozenset(scopes).issubset(allowed):
            raise McpAuthError(
                403, "INSUFFICIENT_NHI_POLICY", "Requested scopes exceed NHI policy."
            )
        if resource != self.resource_uri:
            raise McpAuthError(400, "INVALID_TARGET", "RFC 8707 resource mismatch.")
        code = secrets.token_urlsafe(32)
        with self._lock:
            self._auth_codes[code] = {
                "client_id": client_id,
                "nhi": nhi,
                "scopes": list(scopes),
                "code_challenge": code_challenge,
                "resource": resource,
                "owner_id": owner_id,
                "search_id": search_id,
                "expires_at": time.time() + ttl_seconds,
            }
        return code

    def exchange_authorization_code(
        self,
        *,
        code: str,
        client_id: str,
        code_verifier: str,
        resource: str,
    ) -> dict[str, Any]:
        with self._lock:
            entry = self._auth_codes.pop(code, None)
        if entry is None or entry["expires_at"] <= time.time():
            raise McpAuthError(400, "INVALID_GRANT", "Authorization code expired or invalid.")
        if entry["client_id"] != client_id:
            raise McpAuthError(400, "INVALID_CLIENT", "Client mismatch.")
        if entry["resource"] != resource or resource != self.resource_uri:
            raise McpAuthError(400, "INVALID_TARGET", "RFC 8707 resource indicator mismatch.")
        if not verify_pkce_s256(code_verifier, entry["code_challenge"]):
            raise McpAuthError(400, "INVALID_GRANT", "PKCE S256 verification failed.")

        token = self.issue_nhi_token(
            nhi=entry["nhi"],
            scopes=entry["scopes"],
            owner_id=entry["owner_id"],
            search_id=entry["search_id"],
            resource=resource,
            ttl_seconds=120,
        )
        return {
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": 120,
            "scope": " ".join(sorted(entry["scopes"])),
            "resource": resource,
        }

    def verify_bearer_token(
        self,
        token: str,
        *,
        expected_resource: str | None = None,
        required_scope: str | None = None,
    ) -> VerifiedMcpPrincipal:
        aud = expected_resource or self.resource_uri
        try:
            claims = jwt.decode(
                token,
                self._key,
                algorithms=["HS256"],
                audience=aud,
                issuer=self.issuer,
                options={"require": ["iss", "sub", "aud", "exp", "scope", "act"]},
            )
        except jwt.InvalidAudienceError as exc:
            raise McpAuthError(
                401,
                "INVALID_AUDIENCE",
                "Token audience does not match this MCP resource server (RFC 8707).",
                www_authenticate=www_authenticate_challenge(self.origin, error="invalid_token"),
            ) from exc
        except jwt.PyJWTError as exc:
            raise McpAuthError(
                401,
                "INVALID_TOKEN",
                "Bearer token signature or expiration invalid.",
                www_authenticate=www_authenticate_challenge(self.origin, error="invalid_token"),
            ) from exc

        nhi = str(claims["sub"])
        if nhi not in NHI_SCOPES:
            raise McpAuthError(
                403,
                "UNKNOWN_NHI",
                "Token subject is not a registered agent identity.",
                www_authenticate=www_authenticate_challenge(self.origin, error="invalid_token"),
            )
        jti = str(claims.get("jti") or "")
        act = claims.get("act") if isinstance(claims.get("act"), dict) else {}
        owner_id = str(act.get("owner_id") or "")
        iat = float(claims.get("iat") or 0)
        now = time.time()
        with self._lock:
            if jti and self._revoked_jtis.get(jti, 0.0) > now:
                raise McpAuthError(
                    401,
                    "TOKEN_REVOKED",
                    "Bearer token has been revoked.",
                    www_authenticate=www_authenticate_challenge(self.origin, error="invalid_token"),
                )
            revoked_before = self._revoked_owners_before.get(owner_id)
            if revoked_before is not None and iat <= revoked_before:
                raise McpAuthError(
                    401,
                    "PARENT_SESSION_REVOKED",
                    "Parent session authority was revoked mid-task.",
                    www_authenticate=www_authenticate_challenge(self.origin, error="invalid_token"),
                )
        granted = frozenset(s for s in str(claims["scope"]).split() if s)
        # Re-intersect against authoritative NHI policy to prevent privilege creep.
        effective_scopes = granted & NHI_SCOPES[nhi]  # type: ignore[index]
        if required_scope and required_scope not in effective_scopes:
            raise McpAuthError(
                403,
                "INSUFFICIENT_SCOPE",
                f"NHI {nhi} lacks required scope {required_scope!r}.",
                www_authenticate=www_authenticate_challenge(
                    self.origin, error="insufficient_scope", scope=required_scope
                ),
            )
        act = claims.get("act") or {}
        owner_id = str(act.get("owner_id") or "")
        search_id = str(act.get("search_id") or "")
        if not owner_id or not search_id:
            raise McpAuthError(
                401,
                "INVALID_TOKEN",
                "Missing server-bound actor context.",
                www_authenticate=www_authenticate_challenge(self.origin, error="invalid_token"),
            )
        return VerifiedMcpPrincipal(
            nhi=nhi,
            scopes=effective_scopes,
            resource=aud,
            owner_id=owner_id,
            search_id=search_id,
            run_id=act.get("run_id"),
            op_id=act.get("op_id"),
        )
