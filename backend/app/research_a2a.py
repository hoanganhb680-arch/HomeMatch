"""A2A 1.0 JSON-RPC + SSE Streaming binding for HomeMatch Research Agent (with Signed Agent Card)."""

import asyncio
import base64
import hashlib
import hmac
import json
import time
from json import JSONDecodeError
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, ValidationError
from sqlalchemy import func, select

from .auth import COOKIE_NAME
from .coordinator import ACTIVE, ResearchError, SearchIntent
from .db import A2ATaskEvent, Snapshot, lock_account
from .domain import Versions
from .mcp_auth import McpAuthError

WIRE_VERSION = "1.0"
ENDPOINT = "/v1/a2a/research"


class WireModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SnapshotRequest(WireModel):
    profile_snapshot_ref: UUID
    operation_id: UUID | None = None
    versions: Versions


class DataPart(WireModel):
    mediaType: Literal["application/json"] = "application/json"
    data: SnapshotRequest


class ResearchMessage(WireModel):
    messageId: UUID
    contextId: str | None = None
    role: Literal["ROLE_USER"]
    parts: list[DataPart] = Field(min_length=1, max_length=1)


class SendConfiguration(WireModel):
    returnImmediately: StrictBool = False
    acceptedOutputModes: list[str] | None = None
    historyLength: StrictInt | None = Field(default=None, ge=0)


class SendMessage(WireModel):
    message: ResearchMessage
    configuration: SendConfiguration = Field(default_factory=SendConfiguration)


class TaskID(WireModel):
    id: UUID


class GetTask(TaskID):
    historyLength: StrictInt | None = Field(default=None, ge=0)


class RpcRequest(WireModel):
    jsonrpc: Literal["2.0"]
    id: StrictInt | StrictStr
    method: StrictStr
    params: dict = Field(default_factory=dict)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _canonical_card_bytes(card: dict) -> bytes:
    unsigned = {k: v for k, v in card.items() if k != "signatures"}
    return json.dumps(unsigned, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode(
        "utf-8"
    )


def sign_agent_card(card: dict, signing_key: bytes) -> dict:
    """Attach an A2A 1.0 JWS detached signature over the canonical Agent Card payload."""
    protected = _b64url(
        json.dumps(
            {
                "alg": "HS256",
                "kid": "homematch-a2a-v1",
                "typ": "application/a2a-agent-card+json",
            },
            separators=(",", ":"),
            sort_keys=True,
        ).encode("ascii")
    )
    payload_b64 = _b64url(_canonical_card_bytes(card))
    signing_input = f"{protected}.{payload_b64}".encode("ascii")
    key = hashlib.sha256(b"homematch-a2a-card:" + signing_key).digest()
    sig = _b64url(hmac.new(key, signing_input, hashlib.sha256).digest())
    return {
        **{k: v for k, v in card.items() if k != "signatures"},
        "signatures": [{"protected": protected, "signature": sig}],
    }


def verify_agent_card(signed_card: dict, signing_key: bytes) -> bool:
    """Cryptographically verify a Signed Agent Card against tampering."""
    sigs = signed_card.get("signatures")
    if not isinstance(sigs, list) or not sigs:
        return False
    entry = sigs[0]
    if not isinstance(entry, dict):
        return False
    protected = entry.get("protected")
    provided_sig = entry.get("signature")
    if not isinstance(protected, str) or not isinstance(provided_sig, str):
        return False
    payload_b64 = _b64url(_canonical_card_bytes(signed_card))
    signing_input = f"{protected}.{payload_b64}".encode("ascii")
    key = hashlib.sha256(b"homematch-a2a-card:" + signing_key).digest()
    expected_sig = _b64url(hmac.new(key, signing_input, hashlib.sha256).digest())
    return hmac.compare_digest(expected_sig, provided_sig)


def agent_card(url: str, *, signing_key: bytes | None = None) -> dict:
    card = {
        "name": "HomeMatch P02",
        "description": "Tìm tin thuê nhà theo địa bàn và nhu cầu trong bản chụp hồ sơ của người thuê.",
        "version": "2.0.0",
        "supportedInterfaces": [
            {"protocolBinding": "JSONRPC", "protocolVersion": WIRE_VERSION, "url": url}
        ],
        "securitySchemes": {
            "session": {
                "apiKeySecurityScheme": {
                    "location": "cookie",
                    "name": COOKIE_NAME,
                }
            },
            "oauth2": {
                "httpAuthSecurityScheme": {
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                }
            },
        },
        "securityRequirements": [
            {"schemes": {"session": {"list": []}}},
            {"schemes": {"oauth2": {"list": ["snapshot:read"]}}},
        ],
        "capabilities": {
            "streaming": True,
            "pushNotifications": False,
            "stateTransitionHistory": True,
        },
        "defaultInputModes": ["application/json"],
        "defaultOutputModes": ["application/json"],
        "skills": [
            {
                "id": "hanoi-rental-research",
                "name": "Tìm tin thuê nhà",
                "description": (
                    "Send one JSON data part with profile_snapshot_ref (UUID) and versions "
                    "(current_search and persistent). Supports SendMessage, SendStreamingMessage "
                    "(SSE), SubscribeToTask, GetTask, CancelTask and TASK_STATE_INPUT_REQUIRED."
                ),
                "tags": ["housing", "research", "streaming"],
            }
        ],
    }
    return sign_agent_card(card, signing_key) if signing_key is not None else card


class ProtocolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


TASK_STATES = {
    "QUEUED": "TASK_STATE_SUBMITTED",
    "READING": "TASK_STATE_WORKING",
    "INPUT_REQUIRED": "TASK_STATE_INPUT_REQUIRED",
    "COMPLETED": "TASK_STATE_COMPLETED",
    "FAILED": "TASK_STATE_FAILED",
    "CANCELLED": "TASK_STATE_CANCELED",
    "REJECTED": "TASK_STATE_REJECTED",
    "AUTH_REQUIRED": "TASK_STATE_AUTH_REQUIRED",
}

TERMINAL_A2A_STATES = {
    "TASK_STATE_COMPLETED",
    "TASK_STATE_FAILED",
    "TASK_STATE_CANCELED",
    "TASK_STATE_REJECTED",
    "TASK_STATE_INPUT_REQUIRED",
}


def task_view(receipt):
    status_code = receipt["status"]
    report = receipt.get("report") if isinstance(receipt.get("report"), dict) else {}
    region_opts = (report.get("audit") or {}).get("region_options") or receipt.get("region_options")
    if status_code == "COMPLETED" and region_opts and not report.get("leads"):
        status_code = "INPUT_REQUIRED"
    state = TASK_STATES.get(status_code)
    if not state:
        # A changed profile or expired evidence withdraws this task from the research view.
        raise ProtocolError(-32001, "Task not found")
    status_obj: dict = {"state": state}
    if state == "TASK_STATE_INPUT_REQUIRED" and region_opts:
        status_obj["message"] = {
            "role": "ROLE_AGENT",
            "parts": [
                {
                    "mediaType": "application/json",
                    "data": {
                        "reason": "AMBIGUOUS_REGION",
                        "options": list(region_opts),
                    },
                }
            ],
        }
    task = {
        "id": receipt["id"],
        "contextId": receipt["search_id"],
        "status": status_obj,
    }
    if receipt["status"] == "COMPLETED" and "report" in receipt:
        task["artifacts"] = [
            {
                "artifactId": receipt["id"],
                "name": "Rental research",
                "parts": [{"mediaType": "application/json", "data": receipt["report"]}],
            }
        ]
    return task


def record_a2a_event(db, task_id: str, owner_id: str, event_type: str, payload: dict) -> int:
    seq = (
        db.scalar(select(func.max(A2ATaskEvent.sequence)).where(A2ATaskEvent.task_id == task_id))
        or 0
    ) + 1
    db.add(
        A2ATaskEvent(
            task_id=task_id,
            owner_id=owner_id,
            sequence=seq,
            event_type=event_type,
            payload=payload,
            created_at=time.time(),
        )
    )
    return seq


class ResearchA2A:
    def __init__(self, research):
        self.research = research

    def enqueue_chat(self, db, run, snapshot, *, root, trial_inputs=None, trial=None):
        return self.enqueue(
            db,
            run.owner_id,
            root,
            snapshot,
            run_id=run.id,
            intent=SearchIntent("CHAT", trial_inputs or {}, trial),
        )

    def enqueue(self, db, owner, root, snapshot, *, intent, run_id=None):
        params = SendMessage.model_validate(
            {
                "message": {
                    "messageId": run_id or root,
                    "role": "ROLE_USER",
                    "contextId": snapshot.search_id,
                    "parts": [
                        {
                            "data": {
                                "profile_snapshot_ref": snapshot.id,
                                "operation_id": root,
                                "versions": snapshot.document["versions"],
                            }
                        }
                    ],
                },
                "configuration": {"returnImmediately": True},
            }
        )
        db.flush()
        return self.accept(db, owner, params, run_id=run_id, intent=intent)

    def accept(self, db, owner, params, *, run_id=None, intent=None):
        """The caller holds the account lock until both snapshot and acceptance commit."""
        message = params.message
        request = message.parts[0].data
        snapshot = db.get(Snapshot, str(request.profile_snapshot_ref))
        if snapshot is None or snapshot.owner_id != owner:
            raise ProtocolError(-32001, "Snapshot not found")
        if message.contextId is not None and message.contextId != snapshot.search_id:
            raise ProtocolError(-32602, "Context does not match the snapshot")
        receipt = self.research.submit_snapshot(
            db,
            owner,
            str(message.messageId),
            snapshot,
            request.versions.model_dump(),
            run_id=run_id,
            intent=intent,
            operation_id=str(request.operation_id) if request.operation_id else None,
        )
        existing_events = db.scalar(
            select(func.count())
            .select_from(A2ATaskEvent)
            .where(A2ATaskEvent.task_id == receipt["id"])
        )
        if not existing_events:
            record_a2a_event(
                db,
                receipt["id"],
                owner,
                "status",
                {
                    "taskId": receipt["id"],
                    "contextId": receipt["search_id"],
                    "status": {"state": TASK_STATES.get(receipt["status"], "TASK_STATE_SUBMITTED")},
                    "final": False,
                },
            )
        return receipt

    def submit(self, owner, params):
        with self.research.sessions.begin() as db:
            lock_account(db, owner)
            return self.accept(db, owner, params)

    def read_events(self, owner: str, task_id: str, after_seq: int = 0) -> list[dict]:
        with self.research.sessions() as db:
            rows = db.scalars(
                select(A2ATaskEvent)
                .where(
                    A2ATaskEvent.task_id == task_id,
                    A2ATaskEvent.owner_id == owner,
                    A2ATaskEvent.sequence > after_seq,
                )
                .order_by(A2ATaskEvent.sequence)
            )
            return [
                {"sequence": r.sequence, "event_type": r.event_type, "payload": r.payload}
                for r in rows
            ]

    async def stream_task(self, request_id, owner: str, task_id: str, *, return_immediately=False):
        """Yield A2A 1.0 JSON-RPC 2.0 SSE frames with persisted replay + live status updates."""
        last_state: str | None = None
        for ev in await run_in_threadpool(self.read_events, owner, task_id, 0):
            last_state = (ev["payload"].get("status") or {}).get("state", last_state)
            frame = {"jsonrpc": "2.0", "id": request_id, "result": {"statusUpdate": ev["payload"]}}
            yield f"data: {json.dumps(frame, ensure_ascii=False)}\n\n"

        for _ in range(120):
            receipt = await run_in_threadpool(self.research.get, owner, task_id)
            view = task_view(receipt)
            state = view["status"]["state"]
            is_final = state in TERMINAL_A2A_STATES or return_immediately

            if state != last_state or is_final:
                status_payload = {
                    "taskId": view["id"],
                    "contextId": view["contextId"],
                    "status": view["status"],
                    "final": is_final,
                }
                if state != last_state:
                    with self.research.sessions.begin() as db:
                        record_a2a_event(db, task_id, owner, "status", status_payload)
                last_state = state
                frame = {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {"statusUpdate": status_payload},
                }
                yield f"data: {json.dumps(frame, ensure_ascii=False)}\n\n"

            if state == "TASK_STATE_COMPLETED" and view.get("artifacts"):
                art_frame = {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "result": {
                        "artifactUpdate": {
                            "taskId": view["id"],
                            "contextId": view["contextId"],
                            "artifact": view["artifacts"][0],
                        }
                    },
                }
                yield f"data: {json.dumps(art_frame, ensure_ascii=False)}\n\n"

            if is_final:
                break
            await asyncio.sleep(0.15)

    async def dispatch(self, owner, method, params):
        if method == "SendMessage":
            request = SendMessage.model_validate(params)
            modes = request.configuration.acceptedOutputModes
            if modes and "application/json" not in modes:
                raise ProtocolError(-32005, "Unsupported output media type")
            receipt = await run_in_threadpool(self.submit, owner, request)
            while not request.configuration.returnImmediately and receipt["status"] in ACTIVE:
                await asyncio.sleep(0.25)
                if not await run_in_threadpool(self.research.waiting, owner, receipt["id"]):
                    receipt = await run_in_threadpool(self.research.get, owner, receipt["id"])
            return {"task": task_view(receipt)}
        if method == "GetTask":
            ref = GetTask.model_validate(params)
            return task_view(await run_in_threadpool(self.research.get, owner, str(ref.id)))
        if method == "CancelTask":
            ref = TaskID.model_validate(params)
            receipt = await run_in_threadpool(
                self.research.get, owner, str(ref.id), cancel=True, require_active=True
            )
            view = task_view(receipt)
            with self.research.sessions.begin() as db:
                record_a2a_event(
                    db,
                    view["id"],
                    owner,
                    "status",
                    {
                        "taskId": view["id"],
                        "contextId": view["contextId"],
                        "status": view["status"],
                        "final": True,
                    },
                )
            return view
        if method == "ListTasks":
            raise ProtocolError(-32004, "Unsupported operation")
        if method in {
            "CreateTaskPushNotificationConfig",
            "GetTaskPushNotificationConfig",
            "ListTaskPushNotificationConfigs",
            "DeleteTaskPushNotificationConfig",
        }:
            raise ProtocolError(-32003, "Push notifications not supported")
        if method == "GetExtendedAgentCard":
            raise ProtocolError(-32007, "Extended agent card not configured")
        raise ProtocolError(-32601, "Method not found")


def mount_a2a(app, binding, principal, public_origin, *, signing_key=None, oauth_authority=None):
    key_bytes = (
        signing_key if isinstance(signing_key, bytes) else b"homematch-a2a-local-signing-key"
    )

    @app.get("/.well-known/agent-card.json")
    def card():
        return agent_card(public_origin.rstrip("/") + "/api" + ENDPOINT, signing_key=key_bytes)

    def resolve_owner(request: Request) -> str:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer ") and oauth_authority is not None:
            token = auth_header[7:].strip()
            try:
                verified = oauth_authority.verify_bearer_token(
                    token, required_scope="snapshot:read"
                )
                return verified.owner_id
            except McpAuthError as exc:
                hdrs = {"WWW-Authenticate": exc.www_authenticate} if exc.www_authenticate else None
                raise HTTPException(exc.status_code, exc.detail, headers=hdrs) from None
        return principal(request)

    @app.post(ENDPOINT, name="research_rpc")
    async def research_rpc(request: Request):
        owner = resolve_owner(request)
        request_id = None
        try:
            try:
                body = await request.json()
            except (JSONDecodeError, UnicodeDecodeError) as exc:
                raise ProtocolError(-32700, "Invalid JSON payload") from exc
            try:
                rpc = RpcRequest.model_validate(body)
            except ValidationError as exc:
                raise ProtocolError(-32600, "Invalid JSON-RPC request") from exc
            request_id = rpc.id
            version = request.headers.get("A2A-Version", request.query_params.get("A2A-Version"))
            if version != WIRE_VERSION:
                raise ProtocolError(-32009, "Unsupported A2A version")

            if rpc.method == "SendStreamingMessage":
                req_obj = SendMessage.model_validate(rpc.params)
                receipt = await run_in_threadpool(binding.submit, owner, req_obj)
                return StreamingResponse(
                    binding.stream_task(
                        request_id,
                        owner,
                        receipt["id"],
                        return_immediately=bool(req_obj.configuration.returnImmediately),
                    ),
                    media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
                )
            if rpc.method == "SubscribeToTask":
                ref = TaskID.model_validate(rpc.params)
                # Verify ownership before opening stream.
                await run_in_threadpool(binding.research.get, owner, str(ref.id))
                return StreamingResponse(
                    binding.stream_task(request_id, owner, str(ref.id)),
                    media_type="text/event-stream",
                    headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
                )

            result = await binding.dispatch(owner, rpc.method, rpc.params)
            return {"jsonrpc": "2.0", "id": request_id, "result": result}
        except ProtocolError as error:
            code, message = error.code, str(error)
        except ValidationError:
            code, message = -32602, "Invalid parameters"
        except ResearchError as error:
            code = {"FORBIDDEN": -32001, "NOT_CANCELABLE": -32002, "QUEUE_FULL": -32000}.get(
                error.code, -32602
            )
            message = "Task not found" if code == -32001 else str(error)
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
