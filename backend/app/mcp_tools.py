"""The two F01 business tools. The transport capability is scoped to one exact call."""

import hashlib
import hmac
import json as _json
import secrets
import time
from contextlib import asynccontextmanager, nullcontext
from typing import Any
from uuid import UUID

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import Context, MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .db import Message, Run, Thread
from .domain import Mutation, Operation, ReadScope, Scope, UnresolvedNote, Versions, catalog
from .mcp_auth import McpAuthError, McpOAuth2Authority
from .preferences import Result, fingerprint


class UpdateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: Scope
    expected_versions: Versions
    operations: list[Operation] = Field(max_length=64)
    unresolved_notes: list[UnresolvedNote] = Field(default_factory=list, max_length=12)


class ReadInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scope: ReadScope


class ReadResult(BaseModel):
    status: str = "SUCCESS"
    scope: ReadScope | None = None
    versions: Versions | None = None
    profile: dict | None = None


class McpTools:
    def __init__(self, sessions, preferences, settings):
        self.sessions = sessions
        self.preferences = preferences
        key = settings.mcp_internal_key
        self.key = (
            secrets.token_bytes(32)
            if key == "homematch-compose-local-development"
            else key.encode()
        )
        self.server = MCPServer("HomeMatch preferences", version="1.1", subscriptions=False)

        @self.server.tool(
            annotations=ToolAnnotations(
                title="Read Rental Preferences",
                read_only_hint=True,
                destructive_hint=False,
                idempotent_hint=True,
                open_world_hint=False,
            )
        )
        def get_preferences(scope: ReadScope, ctx: Context) -> ReadResult:
            """Read the authorized rental preference profile at the requested scope."""
            ids = self.authorize(ctx, "get_preferences")
            if not ids:
                return ReadResult(status="FORBIDDEN")
            owner, search, _, _, _ = ids
            return ReadResult.model_validate(
                self.preferences.read(owner, search, scope.value) or {"status": "FORBIDDEN"}
            )

        @self.server.tool(
            annotations=ToolAnnotations(
                title="Update Rental Preferences",
                read_only_hint=False,
                destructive_hint=False,
                idempotent_hint=True,
                open_world_hint=False,
            )
        )
        def update_preferences(
            scope: Scope,
            expected_versions: Versions,
            operations: list[Operation],
            ctx: Context,
            unresolved_notes: list[UnresolvedNote] | None = None,
        ) -> Result:
            """Batch only explicit current user requirements with exact quotes. Exclude hypothetical,
            historical, third-party or informational statements. Persistent scope needs an exact
            scope_evidence excerpt for each operation or note showing explicit consent for that item.
            Preserve unsupported combined conditions as unresolved notes. Return a commit receipt."""
            ids = self.authorize(ctx, "update_preferences")
            if not ids:
                return Result(status="FORBIDDEN")
            owner, search, run_id, message_id, operation_id = ids
            mutation = Mutation(
                operation_id=operation_id,
                scope=scope,
                expected_versions=expected_versions,
                operations=operations,
                unresolved_notes=unresolved_notes or [],
            )
            return self.preferences.update(
                owner, search, mutation, run_id=run_id, message_id=message_id
            )

        self.app = self.server.streamable_http_app(
            streamable_http_path="/", json_response=True, stateless_http=True
        )

    def metadata(self, run_id, op_id, name, arguments):
        digest = fingerprint([run_id, op_id, name, arguments])
        signature = hmac.new(self.key, digest.encode(), hashlib.sha256).hexdigest()
        return {"homematch/context": [run_id, op_id, signature]}

    def authorize(self, ctx, name):
        request = ctx.request_context
        token = (request.meta or {}).get("homematch/context")
        if (
            not isinstance(token, list)
            or len(token) != 3
            or not all(isinstance(v, str) for v in token)
        ):
            return None
        run_id, op_id, signature = token
        arguments = (request.params or {}).get("arguments", {})
        expected = self.metadata(run_id, op_id, name, arguments)["homematch/context"][2]
        if not hmac.compare_digest(expected, signature):
            return None
        try:
            UUID(op_id)
        except ValueError:
            return None
        with self.sessions() as db:
            run = db.get(Run, run_id)
            if not run or run.status != "RUNNING" or run.cancelled or run.deadline <= time.time():
                return None
            thread = db.get(Thread, run.thread_id)
            source = db.scalar(
                select(Message.id).where(Message.run_id == run.id, Message.role == "user")
            )
            if thread and thread.owner_id == run.owner_id and source:
                return run.owner_id, thread.search_id, run.id, source, op_id
        return None

    @asynccontextmanager
    async def lifespan(self):
        # The modular monolith uses the same Streamable HTTP app as the mounted /mcp endpoint.
        # The client and HTTP connection pool are shared. Authentication is per-request metadata.
        async with (
            self.app.router.lifespan_context(self.app),
            httpx2.AsyncClient(transport=httpx2.ASGITransport(app=self.app)) as http,
        ):
            transport = streamable_http_client("http://127.0.0.1:8000/", http_client=http)
            async with Client(transport, mode="2026-07-28", input_required_max_rounds=0) as client:
                await client.list_tools()
                self.client = client
                yield

    async def call(self, run_id, operation_id, name, arguments, timeout):
        meta = self.metadata(run_id, operation_id, name, arguments)
        result = await self.client.call_tool(
            name, arguments, read_timeout_seconds=timeout, meta=meta
        )
        if result.is_error or not isinstance(result.structured_content, dict):
            return {"status": "INVALID_INPUT", "detail": "Công cụ không chấp nhận yêu cầu."}
        return result.structured_content


class McpV2Bus:
    """Unified MCP 2026-07-28 server covering F01–F05 with OAuth 2.1, ToolAnnotations & Resources."""

    def __init__(
        self,
        sessions,
        preferences,
        catalog_service,
        saved_offers_service,
        settings,
        *,
        audit_hook=None,
        telemetry=None,
    ):
        self.sessions = sessions
        self.preferences = preferences
        self.catalog = catalog_service
        self.saved_offers = saved_offers_service
        self.settings = settings
        self._audit = audit_hook
        self.telemetry = telemetry
        key = settings.mcp_internal_key
        raw_key = (
            secrets.token_bytes(32)
            if key == "homematch-compose-local-development"
            else key.encode()
        )
        self.authority = McpOAuth2Authority(raw_key, origin=settings.auth_origin)
        self.server = MCPServer("HomeMatch MCP 2026-07-28", version="2.0", subscriptions=False)

        def _traceparent(ctx: Context) -> str | None:
            meta = ctx.request_context.meta or {}
            tp = meta.get("traceparent")
            return tp if isinstance(tp, str) and tp.strip() else None

        def _tool_ctx(tool_name: str, ctx: Context, principal=None):
            if self.telemetry is None:
                return nullcontext()
            return self.telemetry.tool_span(
                tool_name,
                agent_name=getattr(principal, "nhi", None),
                conversation_id=getattr(principal, "run_id", None)
                or getattr(principal, "search_id", None),
                tool_type="mcp_tool",
                parent_traceparent=_traceparent(ctx),
            )

        def _authorize(ctx: Context, required_scope: str):
            meta = ctx.request_context.meta or {}
            token = meta.get("homematch/bearer")
            if not isinstance(token, str) or not token:
                if self._audit:
                    self._audit(
                        "MCP_AUTHZ_DENIED",
                        {"reason": "missing_bearer", "scope": required_scope},
                    )
                return None
            try:
                return self.authority.verify_bearer_token(token, required_scope=required_scope)
            except McpAuthError as exc:
                if self._audit:
                    self._audit(
                        "MCP_AUTHZ_DENIED",
                        {"reason": exc.code, "scope": required_scope},
                    )
                return None

        @self.server.tool(
            annotations=ToolAnnotations(
                title="Get Preferences",
                read_only_hint=True,
                destructive_hint=False,
                idempotent_hint=True,
                open_world_hint=False,
            ),
            structured_output=True,
        )
        def get_preferences(scope: ReadScope, ctx: Context) -> dict[str, Any]:
            """Read authenticated profile at requested scope (requires profile:read)."""
            principal = _authorize(ctx, "profile:read")
            with _tool_ctx("get_preferences", ctx, principal) as span:
                if not principal:
                    if span is not None:
                        span.set_attribute("error.type", "FORBIDDEN")
                    return {"status": "FORBIDDEN"}
                return self.preferences.read(
                    principal.owner_id, principal.search_id, scope.value
                ) or {"status": "FORBIDDEN"}

        @self.server.tool(
            annotations=ToolAnnotations(
                title="Update Preferences",
                read_only_hint=False,
                destructive_hint=False,
                idempotent_hint=True,
                open_world_hint=False,
            )
        )
        def update_preferences(
            scope: Scope,
            expected_versions: Versions,
            operations: list[Operation],
            ctx: Context,
            unresolved_notes: list[UnresolvedNote] | None = None,
        ) -> Result:
            """Commit atomic preference updates (requires profile:write; only nhi:pref-agent)."""
            principal = _authorize(ctx, "profile:write")
            with _tool_ctx("update_preferences", ctx, principal) as span:
                if not principal or not principal.op_id:
                    if span is not None:
                        span.set_attribute("error.type", "FORBIDDEN")
                    return Result(status="FORBIDDEN")
                mutation = Mutation(
                    operation_id=principal.op_id,
                    scope=scope,
                    expected_versions=expected_versions,
                    operations=operations,
                    unresolved_notes=unresolved_notes or [],
                )
                return self.preferences.update(
                    principal.owner_id,
                    principal.search_id,
                    mutation,
                    run_id=principal.run_id,
                )

        @self.server.tool(
            annotations=ToolAnnotations(
                title="Search Public Catalog",
                read_only_hint=True,
                destructive_hint=False,
                idempotent_hint=True,
                open_world_hint=False,
            ),
            structured_output=True,
        )
        def search_catalog(
            ctx: Context,
            q: str | None = None,
            region: str | None = None,
            district: str | None = None,
            max_rent: int | None = None,
            limit: int = 20,
        ) -> dict[str, Any]:
            """Query F05 deduplicated rental catalog matched live against profile (catalog:read)."""
            principal = _authorize(ctx, "catalog:read")
            with _tool_ctx("search_catalog", ctx, principal) as span:
                if not principal:
                    if span is not None:
                        span.set_attribute("error.type", "FORBIDDEN")
                    return {"status": "FORBIDDEN"}
                return self.catalog.list_listings(
                    principal.owner_id,
                    search_id=principal.search_id,
                    q=q,
                    region=region,
                    district=district,
                    max_rent=max_rent,
                    limit=max(1, min(limit, 60)),
                )

        @self.server.tool(
            annotations=ToolAnnotations(
                title="List Saved Offers",
                read_only_hint=True,
                destructive_hint=False,
                idempotent_hint=True,
                open_world_hint=False,
            ),
            structured_output=True,
        )
        def list_saved_offers(ctx: Context) -> dict[str, Any]:
            """List F03 saved offers for the active search (saved_offers:read)."""
            principal = _authorize(ctx, "saved_offers:read")
            with _tool_ctx("list_saved_offers", ctx, principal) as span:
                if not principal:
                    if span is not None:
                        span.set_attribute("error.type", "FORBIDDEN")
                    return {"status": "FORBIDDEN"}
                return self.saved_offers.list(principal.owner_id, principal.search_id)

        @self.server.tool(
            annotations=ToolAnnotations(
                title="Evaluate F04 Decision Matrix",
                read_only_hint=True,
                destructive_hint=False,
                idempotent_hint=True,
                open_world_hint=False,
            ),
            structured_output=True,
        )
        def evaluate_decision(
            ctx: Context,
            occupants: int | None = None,
            budget_cap_vnd: int | None = None,
        ) -> dict[str, Any]:
            """Run deterministic F04 cashflow, Minimax Regret & VOI v2 ranking (decision:compute)."""
            principal = _authorize(ctx, "decision:compute")
            with _tool_ctx("evaluate_decision", ctx, principal) as span:
                if not principal:
                    if span is not None:
                        span.set_attribute("error.type", "FORBIDDEN")
                    return {"status": "FORBIDDEN"}
                from .saved_offers import DecisionRequest

                req = (
                    DecisionRequest(occupants=occupants, budget_cap_vnd=budget_cap_vnd)
                    if (occupants is not None or budget_cap_vnd is not None)
                    else None
                )
                return self.saved_offers.analyze(principal.owner_id, principal.search_id, body=req)

        @self.server.resource("homematch://policy/field-catalog", mime_type="application/json")
        def field_catalog_resource() -> str:
            import json

            return json.dumps({"fields": catalog()}, ensure_ascii=False)

        @self.server.resource("homematch://catalog/sources", mime_type="application/json")
        def catalog_sources_resource() -> str:
            import json

            return json.dumps(self.catalog.sources_status(), ensure_ascii=False)

        @self.server.resource("homematch://policy/nhi-scopes", mime_type="application/json")
        def nhi_scopes_resource() -> str:
            import json

            from .agents.state import NHI_SCOPES

            return json.dumps(
                {nhi: sorted(scopes) for nhi, scopes in NHI_SCOPES.items()}, ensure_ascii=False
            )

        self.app = self.server.streamable_http_app(
            streamable_http_path="/", json_response=True, stateless_http=True
        )

        inner_app = self.app
        authority = self.authority
        audit_fn = self._audit

        async def _http_auth_gate(scope, receive, send):
            """RFC 9728 / OAuth 2.1 HTTP gate for mounted `/mcp/v2` Streamable HTTP endpoint."""
            if scope.get("type") != "http":
                await inner_app(scope, receive, send)
                return

            headers = {
                k.decode("latin1").lower(): v.decode("latin1")
                for k, v in (scope.get("headers") or [])
            }
            auth_header = headers.get("authorization", "")
            token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
            deny_code: str | None = None
            if not token:
                deny_code = "MISSING_BEARER_TOKEN"
            else:
                try:
                    authority.verify_bearer_token(token)
                except McpAuthError as exc:
                    deny_code = exc.code

            if deny_code is not None:
                if audit_fn:
                    audit_fn(
                        "MCP_HTTP_AUTH_DENIED",
                        {"reason": deny_code, "path": scope.get("path", "")},
                    )
                body = _json.dumps(
                    {
                        "error": "unauthorized",
                        "code": deny_code,
                        "resource_metadata": f"{authority.origin}/.well-known/oauth-protected-resource",
                    }
                ).encode("utf-8")
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (
                                b"www-authenticate",
                                authority.www_authenticate_header().encode("latin1"),
                            ),
                            (b"content-length", str(len(body)).encode("latin1")),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return

            normalized_scope = scope
            if scope.get("path") in ("", "/"):
                normalized_scope = {**scope, "path": "/"}
            await inner_app(normalized_scope, receive, send)

        self.http_app = _http_auth_gate
