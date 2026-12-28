"""A2A 1.0 JSON-RPC binding for the snapshot-based P02 research skill."""

import asyncio
from json import JSONDecodeError
from typing import Literal
from uuid import UUID

from fastapi import Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, ValidationError

from .auth import COOKIE_NAME
from .coordinator import ACTIVE, ResearchError, SearchIntent
from .db import Snapshot, lock_account
from .domain import Versions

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


def agent_card(url):
    return {
        "name": "HomeMatch P02",
        "description": "Tìm tin thuê nhà theo địa bàn và nhu cầu trong bản chụp hồ sơ của người thuê.",
        "version": "1.0.0",
        "supportedInterfaces": [
            {"protocolBinding": "JSONRPC", "protocolVersion": WIRE_VERSION, "url": url}
        ],
        "securitySchemes": {
            "session": {
                "apiKeySecurityScheme": {
                    "location": "cookie",
                    "name": COOKIE_NAME,
                }
            }
        },
        "securityRequirements": [{"schemes": {"session": {"list": []}}}],
        "capabilities": {"streaming": False, "pushNotifications": False},
        "defaultInputModes": ["application/json"],
        "defaultOutputModes": ["application/json"],
        "skills": [
            {
                "id": "hanoi-rental-research",
                "name": "Tìm tin thuê nhà",
                "description": (
                    "Send one JSON data part with profile_snapshot_ref (UUID) and versions "
                    "(current_search and persistent). Replay with the same UUID messageId. Supply a stable UUID operation_id to correlate new deliveries."
                ),
                "tags": ["housing", "research"],
            }
        ],
    }


class ProtocolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


TASK_STATES = {
    "QUEUED": "TASK_STATE_SUBMITTED",
    "READING": "TASK_STATE_WORKING",
    "COMPLETED": "TASK_STATE_COMPLETED",
    "FAILED": "TASK_STATE_FAILED",
    "CANCELLED": "TASK_STATE_CANCELED",
}


def task_view(receipt):
    state = TASK_STATES.get(receipt["status"])
    if not state:
        # A changed profile or expired evidence withdraws this task from the research view.
        raise ProtocolError(-32001, "Task not found")
    task = {
        "id": receipt["id"],
        "contextId": receipt["search_id"],
        "status": {"state": state},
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
        return self.research.submit_snapshot(
            db,
            owner,
            str(message.messageId),
            snapshot,
            request.versions.model_dump(),
            run_id=run_id,
            intent=intent,
            operation_id=str(request.operation_id) if request.operation_id else None,
        )

    def submit(self, owner, params):
        with self.research.sessions.begin() as db:
            lock_account(db, owner)
            return self.accept(db, owner, params)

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
            return task_view(receipt)
        if method in {"SubscribeToTask", "SendStreamingMessage", "ListTasks"}:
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


def mount_a2a(app, binding, principal, public_origin):
    @app.get("/.well-known/agent-card.json")
    def card():
        return agent_card(public_origin.rstrip("/") + "/api" + ENDPOINT)

    @app.post(ENDPOINT, name="research_rpc")
    async def research_rpc(request: Request, owner: str = Depends(principal)):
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
