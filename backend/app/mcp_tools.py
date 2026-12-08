"""The two F01 business tools. The transport capability is scoped to one exact call."""

import hashlib
import hmac
import secrets
import time
from contextlib import asynccontextmanager
from uuid import UUID

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.mcpserver import Context, MCPServer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .db import Message, Run, Thread
from .domain import Mutation, Operation, ReadScope, Scope, UnresolvedNote, Versions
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

        @self.server.tool()
        def get_preferences(scope: ReadScope, ctx: Context) -> ReadResult:
            """Read the authorized rental preference profile at the requested scope."""
            ids = self.authorize(ctx, "get_preferences")
            if not ids:
                return ReadResult(status="FORBIDDEN")
            owner, search, _, _, _ = ids
            return ReadResult.model_validate(
                self.preferences.read(owner, search, scope.value) or {"status": "FORBIDDEN"}
            )

        @self.server.tool()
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
