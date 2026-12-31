"""Durable HITL Execution Engine using LangGraph 1.2 `interrupt()` & `Command(resume=...)` (Task 18 / E22).

Guarantees:
1. High-risk actions (sending landlord Zalo inquiry bundles, accepting irreversible fee/contract
   negotiation drafts, or confirming Tier-3 indirect preferences) pause via `langgraph.types.interrupt()`
   and persist durably to `hitl_approvals`.
2. Resuming strictly verifies account ownership, non-expiration (`410 HITL_EXPIRED`), and
   single-decision idempotency (`409 HITL_ALREADY_DECIDED`).
3. Background workers claim `APPROVED` items via PostgreSQL `FOR UPDATE SKIP LOCKED`, guaranteeing
   exactly-once delivery without locking other accounts or threads.
"""

from __future__ import annotations

import time
from typing import Any, Literal, TypedDict
from uuid import UUID

from fastapi import Depends, FastAPI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .agents.guardrail_critic import detect_prompt_injection
from .auth import record_security_event
from .chat import ChatError
from .db import HitlApproval, Search, uid

HitlActionType = Literal["LANDLORD_INQUIRY", "PREFERENCE_CONFIRM", "NEGOTIATION_DRAFT"]

DEFAULT_HITL_TTL_SECONDS = 24 * 3600
DEPOSIT_SAFETY_NOTICE = (
    "Cảnh báo an toàn: Không chuyển khoản tiền cọc hoặc phí giữ chỗ trước khi trực tiếp xem phòng "
    "và xác minh giấy tờ chính chủ."
)


class HitlGraphState(TypedDict, total=False):
    approval_id: str
    action_type: str
    draft_message: str
    safety_notice: str
    approved: bool
    final_message: str
    decision_note: str
    status: str


class CreateHitlApprovalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    search_id: UUID
    action_type: HitlActionType
    idempotency_key: str = Field(min_length=4, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)
    ttl_seconds: int = Field(default=DEFAULT_HITL_TTL_SECONDS, ge=60, le=7 * 24 * 3600)


class ResumeHitlApprovalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    approved: bool
    edited_message: str | None = Field(default=None, max_length=2_000)
    note: str = Field(default="", max_length=500)


def _build_hitl_graph(checkpointer=None):
    """Compile a LangGraph 1.2 StateGraph with real `interrupt()` human-review checkpoint."""
    builder = StateGraph(HitlGraphState)

    def prepare_draft(state: HitlGraphState) -> dict[str, Any]:
        return {
            "safety_notice": DEPOSIT_SAFETY_NOTICE,
            "status": "PENDING",
        }

    def human_review(state: HitlGraphState) -> dict[str, Any]:
        decision = interrupt(
            {
                "approval_id": state["approval_id"],
                "action_type": state["action_type"],
                "draft_message": state["draft_message"],
                "safety_notice": state["safety_notice"],
            }
        )
        approved = bool((decision or {}).get("approved"))
        edited = (decision or {}).get("edited_message")
        final_msg = (
            edited.strip() if isinstance(edited, str) and edited.strip() else state["draft_message"]
        )
        note = str((decision or {}).get("note") or "")
        return {
            "approved": approved,
            "final_message": final_msg,
            "decision_note": note,
            "status": "APPROVED" if approved else "REJECTED",
        }

    def finalize_action(state: HitlGraphState) -> dict[str, Any]:
        return {
            "status": state["status"],
            "final_message": state.get("final_message") or state["draft_message"],
        }

    builder.add_node("prepare_draft", prepare_draft)
    builder.add_node("human_review", human_review)
    builder.add_node("finalize_action", finalize_action)
    builder.add_edge(START, "prepare_draft")
    builder.add_edge("prepare_draft", "human_review")
    builder.add_edge("human_review", "finalize_action")
    builder.add_edge("finalize_action", END)
    return builder.compile(checkpointer=checkpointer or InMemorySaver())


class DurableHitlService:
    """Persists and coordinates LangGraph interrupt/resume approvals with SKIP LOCKED claims."""

    def __init__(self, sessions, *, checkpointer=None):
        self.sessions = sessions
        self.checkpointer = checkpointer or InMemorySaver()
        self.graph = _build_hitl_graph(self.checkpointer)

    @staticmethod
    def _serialize(row: HitlApproval) -> dict[str, Any]:
        final_msg = (
            (row.edited_payload or {}).get("final_message")
            or (row.payload or {}).get("draft_message")
            or ""
        )
        return {
            "id": row.id,
            "search_id": row.search_id,
            "action_type": row.action_type,
            "status": row.status,
            "interrupted": row.status == "PENDING",
            "idempotency_key": row.idempotency_key,
            "payload": row.payload,
            "edited_payload": row.edited_payload,
            "final_message": final_msg,
            "decision_note": row.decision_note,
            "safety_notice": DEPOSIT_SAFETY_NOTICE,
            "created_at": row.created_at,
            "decided_at": row.decided_at,
            "expires_at": row.expires_at,
        }

    def request_approval(self, owner_id: str, body: CreateHitlApprovalInput) -> dict[str, Any]:
        search_id = str(body.search_id)
        now = time.time()
        draft_msg = str(body.payload.get("draft_message") or "").strip()
        if not draft_msg:
            raise ChatError(422, "INVALID_INPUT", "Thiếu nội dung draft_message cần duyệt.")

        inj, rule = detect_prompt_injection(draft_msg)
        if inj:
            record_security_event(
                self.sessions,
                "hitl_draft_injection_blocked",
                actor_id=owner_id,
                detail={"rule": rule, "action_type": body.action_type},
            )
            raise ChatError(
                422, "UNSAFE_DRAFT", "Nội dung dự thảo chứa dấu hiệu bất thường và đã bị chặn."
            )

        with self.sessions.begin() as db:
            search_row = db.get(Search, search_id)
            if search_row is None or search_row.owner_id != owner_id:
                raise ChatError(403, "FORBIDDEN", "Bạn không có quyền truy cập đợt tìm nhà này.")

            existing = db.scalar(
                select(HitlApproval).where(
                    HitlApproval.owner_id == owner_id,
                    HitlApproval.idempotency_key == body.idempotency_key,
                )
            )
            if existing is not None:
                return self._serialize(existing)

            approval_id = uid()
            ckpt_thread = f"hitl:{approval_id}"
            row = HitlApproval(
                id=approval_id,
                owner_id=owner_id,
                search_id=search_id,
                action_type=body.action_type,
                status="PENDING",
                idempotency_key=body.idempotency_key,
                checkpoint_thread_id=ckpt_thread,
                payload=dict(body.payload),
                edited_payload=None,
                decision_note="",
                created_at=now,
                decided_at=None,
                expires_at=now + body.ttl_seconds,
            )
            db.add(row)

        # Invoke LangGraph up to the durable `interrupt()` boundary (outside DB lock!)
        config = {"configurable": {"thread_id": ckpt_thread}}
        result = self.graph.invoke(
            {
                "approval_id": approval_id,
                "action_type": body.action_type,
                "draft_message": draft_msg,
            },
            config=config,
        )
        interrupts = result.get("__interrupt__") or []
        with self.sessions() as db:
            saved = db.get(HitlApproval, approval_id)
            out = self._serialize(saved)
            out["interrupt_count"] = len(interrupts)
            return out

    def list_approvals(self, owner_id: str, search_id: str) -> list[dict[str, Any]]:
        with self.sessions() as db:
            search_row = db.get(Search, search_id)
            if search_row is None or search_row.owner_id != owner_id:
                raise ChatError(403, "FORBIDDEN", "Bạn không có quyền truy cập đợt tìm nhà này.")
            rows = list(
                db.scalars(
                    select(HitlApproval)
                    .where(
                        HitlApproval.owner_id == owner_id,
                        HitlApproval.search_id == search_id,
                    )
                    .order_by(HitlApproval.created_at.desc())
                )
            )
        return [self._serialize(r) for r in rows]

    def resume_approval(
        self, owner_id: str, approval_id: str, body: ResumeHitlApprovalInput
    ) -> dict[str, Any]:
        now = time.time()
        with self.sessions() as db:
            row = db.get(HitlApproval, approval_id)
            if row is None or row.owner_id != owner_id:
                raise ChatError(404, "HITL_NOT_FOUND", "Không tìm thấy yêu cầu phê duyệt.")
            if row.status != "PENDING":
                raise ChatError(
                    409, "HITL_ALREADY_DECIDED", "Yêu cầu phê duyệt này đã được xử lý trước đó."
                )
            if now >= row.expires_at:
                with self.sessions.begin() as wdb:
                    stale = wdb.get(HitlApproval, approval_id)
                    if stale is not None and stale.status == "PENDING":
                        stale.status = "EXPIRED"
                raise ChatError(410, "HITL_EXPIRED", "Yêu cầu phê duyệt đã hết hạn.")
            ckpt_thread = row.checkpoint_thread_id
            draft_msg = str((row.payload or {}).get("draft_message") or "")

        if body.edited_message:
            inj, rule = detect_prompt_injection(body.edited_message)
            if inj:
                raise ChatError(
                    422, "UNSAFE_DRAFT", f"Nội dung chỉnh sửa bị chặn bởi bộ lọc an toàn ({rule})."
                )

        # Resume LangGraph checkpoint via Command(resume=...) if present; fallback deterministically
        # if the process restarted with an ephemeral checkpointer so DB durability always survives!
        config = {"configurable": {"thread_id": ckpt_thread}}
        snapshot = self.graph.get_state(config)
        if snapshot and snapshot.next:
            out_state = self.graph.invoke(
                Command(
                    resume={
                        "approved": body.approved,
                        "edited_message": body.edited_message,
                        "note": body.note,
                    }
                ),
                config=config,
            )
            new_status = str(
                out_state.get("status") or ("APPROVED" if body.approved else "REJECTED")
            )
            final_msg = str(out_state.get("final_message") or body.edited_message or draft_msg)
        else:
            new_status = "APPROVED" if body.approved else "REJECTED"
            final_msg = (body.edited_message or draft_msg).strip()

        with self.sessions.begin() as db:
            locked = db.scalar(
                select(HitlApproval)
                .where(HitlApproval.id == approval_id, HitlApproval.owner_id == owner_id)
                .with_for_update()
            )
            if locked is None:
                raise ChatError(404, "HITL_NOT_FOUND", "Không tìm thấy yêu cầu phê duyệt.")
            if locked.status != "PENDING":
                raise ChatError(
                    409, "HITL_ALREADY_DECIDED", "Yêu cầu phê duyệt này đã được xử lý trước đó."
                )
            locked.status = new_status
            locked.decided_at = now
            locked.decision_note = body.note
            locked.edited_payload = {
                "final_message": final_msg,
                "edited": bool(body.edited_message and body.edited_message.strip() != draft_msg),
            }
            serialized = self._serialize(locked)

        record_security_event(
            self.sessions,
            f"hitl_{new_status.lower()}",
            actor_id=owner_id,
            detail={"approval_id": approval_id, "action_type": serialized["action_type"]},
        )
        return serialized

    def claim_approved_batch(self, *, limit: int = 10) -> list[dict[str, Any]]:
        """Worker-safe exactly-once claim using PostgreSQL `FOR UPDATE SKIP LOCKED`."""
        now = time.time()
        claimed: list[dict[str, Any]] = []
        with self.sessions.begin() as db:
            stmt = (
                select(HitlApproval)
                .where(HitlApproval.status == "APPROVED", HitlApproval.expires_at > now)
                .order_by(HitlApproval.decided_at.asc(), HitlApproval.id.asc())
                .limit(max(1, int(limit)))
            )
            if db.bind is not None and db.bind.dialect.name == "postgresql":
                stmt = stmt.with_for_update(skip_locked=True)
            rows = list(db.scalars(stmt))
            for row in rows:
                row.status = "EXECUTED"
                claimed.append(self._serialize(row))
        return claimed


def mount_hitl(app: FastAPI, service: DurableHitlService, principal) -> None:
    app.state.hitl = service

    @app.post("/v1/hitl/approvals", status_code=202)
    def create_hitl_approval(
        body: CreateHitlApprovalInput,
        owner: str = Depends(principal),
    ):
        return service.request_approval(owner, body)

    @app.get("/v1/hitl/approvals")
    def list_hitl_approvals(
        search_id: UUID,
        owner: str = Depends(principal),
    ):
        return {"items": service.list_approvals(owner, str(search_id))}

    @app.post("/v1/hitl/approvals/{approval_id}/resume")
    def resume_hitl_approval(
        approval_id: UUID,
        body: ResumeHitlApprovalInput,
        owner: str = Depends(principal),
    ):
        return service.resume_approval(owner, str(approval_id), body)
