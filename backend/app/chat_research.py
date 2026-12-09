"""Consume committed chat handoffs. Only source queries run outside the account lock."""

import asyncio
import logging
import time

from sqlalchemy import and_, or_, select

from .db import Run, Snapshot, lock_account, uid
from .elicitation import Envelope, Question, eligible
from .research_pilot import discover

logger = logging.getLogger(__name__)


def visible_research(report, snapshot_versions, current_versions):
    """Project an immutable search against the profile visible on this read."""
    if (
        report["status"] in {"COMPLETED", "READING", "QUEUED"}
        and snapshot_versions != current_versions
    ):
        return {"status": "STALE"}
    return {key: value for key, value in report.items() if key not in {"lease", "lease_until"}}


def search_inputs(profile):
    items = profile["profile"]["items"]

    def known(field):
        item = items.get(field, {})
        return item.get("value") if item.get("state") == "KNOWN" else None

    area = known("location.area") or known("location.anchor") or ""
    maximum = items.get("budget.max", {})
    ceiling = None if maximum.get("strength") == "SOFT" else known("budget.max")
    return area, ceiling


def interrupt_search(state):
    pending = state.get("pending_search")
    return dict(state, pending_search=dict(pending, interrupted=True)) if pending else state


def resolve_search_turn(state, reply, profile, run_id):
    """Prepare a transition. The caller commits it only after checking directive evidence."""
    pending = state.get("pending_search")
    directive = reply.user_directive
    kind = directive.kind if directive else None
    if kind == "DEFER_SEARCH":
        return (
            Envelope(
                reply_text="Mình sẽ chờ bạn nhắn khi muốn tìm tiếp.", user_directive=directive
            ),
            None,
            None,
        )
    if kind == "REQUEST_SEARCH":
        pending = (
            {"request_run_id": run_id} if not pending or pending.get("interrupted") else pending
        )
    continues = kind == "CONTINUE_SEARCH" and pending and not pending.get("interrupted")
    if kind not in ("REQUEST_SEARCH", "HANDOFF") and not continues:
        return reply, pending, None
    area, ceiling = search_inputs(profile)
    items = profile["profile"]["items"]
    needs_area = not area and items.get("location.area", {}).get("state") != "INDIFFERENT"
    needs_budget = items.get("budget.max", {}).get("state") not in {"KNOWN", "INDIFFERENT"}
    if kind != "HANDOFF" and (needs_area or needs_budget):
        field, question = (
            ("location.area", "Bạn muốn thuê ở khu vực nào của Hà Nội?")
            if needs_area
            else ("budget.max", "Bạn muốn tiền thuê phòng tối đa khoảng bao nhiêu mỗi tháng?")
        )
        pending = dict(pending, waiting_for=field)
        if field not in eligible(profile, state):
            return (
                Envelope(
                    reply_text="Mình sẽ giữ yêu cầu tìm cho khi bạn bổ sung nhu cầu.",
                    user_directive=directive,
                ),
                pending,
                None,
            )
        return (
            Envelope(
                reply_text=question,
                questions=[Question(kind="CLARIFY", field=field)],
                question_fields=[field],
                user_directive=directive,
            ),
            pending,
            None,
        )
    place = area or "Hà Nội"
    budget = (
        " với tiền thuê tối đa " + f"{ceiling:,}".replace(",", ".") + " ₫/tháng"
        if ceiling is not None
        else ""
    )
    answer = Envelope(
        reply_text=f"Mình bắt đầu tìm phòng ở {place}{budget}.",
        user_directive=directive,
        handoff_requested=kind == "HANDOFF",
    )
    return answer, None, pending["request_run_id"] if pending else run_id


class ChatResearch:
    def __init__(self, sessions, preferences):
        self.sessions = sessions
        self.preferences = preferences

    def claim(self):
        task = Run.result["research"]
        ready = or_(
            task["status"].as_string() == "QUEUED",
            and_(
                task["status"].as_string() == "READING",
                task["lease_until"].as_float() < time.time(),
            ),
        )
        with self.sessions.begin() as db:
            selected = db.execute(
                select(Run.owner_id, Run.id).where(ready).order_by(Run.created_at).limit(1)
            ).first()
            if not selected:
                return None
            owner, run_id = selected
            lock_account(db, owner)
            run = db.scalar(select(Run).where(Run.id == run_id, ready))
            if run is None:
                return None
            snapshot = db.get(Snapshot, run.result["profile_snapshot_ref"])
            if not snapshot or snapshot.owner_id != owner:
                run.result = dict(run.result, research={"status": "FAILED"})
                return None
            versions = snapshot.document["versions"]
            if (
                self.preferences.snapshot(self.preferences.rows(db, owner, snapshot.search_id))[
                    "versions"
                ]
                != versions
            ):
                run.result = dict(run.result, research={"status": "STALE"})
                return None
            area, ceiling = search_inputs(snapshot.document)

            token = uid()
            run.result = dict(
                run.result,
                research={"status": "READING", "lease": token, "lease_until": time.time() + 60},
            )
            return (
                owner,
                run_id,
                token,
                snapshot.search_id,
                versions,
                ceiling,
                area,
                snapshot.document["profile"],
            )

    async def process_one(self):
        claim = self.claim()
        if claim is None:
            return False
        owner, run_id, token, search_id, versions, ceiling, area, document = claim
        try:
            async with asyncio.timeout(45):
                found = await discover(ceiling, area, document=document)
            result = {
                "status": "COMPLETED"
                if any(s["status"] == "OK" for s in found["sources"])
                else "FAILED",
                "area": found["area"],
                "max_rent_vnd": ceiling,
                "min_floor_area_m2": found.get("min_floor_area_m2"),
                "unverified_conditions": found.get("unverified_conditions", []),
                "uncertain": [lead.model_dump(mode="json") for lead in found.get("uncertain", [])],
                "checked_at": found["checked_at"].isoformat(),
                "sources": found["sources"],
                "leads": [lead.model_dump(mode="json") for lead in found["leads"]],
            }
        except Exception as exc:  # noqa: BLE001 - persist a terminal state for a failed source adapter.
            logger.warning("research_read_failed error_class=%s", type(exc).__name__)
            result = {"status": "FAILED"}
        with self.sessions.begin() as db:
            lock_account(db, owner)
            run = db.get(Run, run_id)
            if run and run.result.get("research", {}).get("lease") == token:
                if (
                    self.preferences.snapshot(self.preferences.rows(db, owner, search_id))[
                        "versions"
                    ]
                    != versions
                ):
                    result = {"status": "STALE"}
                run.result = dict(run.result, research=result)
        return True

    async def serve(self):
        while True:
            try:
                if await self.process_one():
                    continue
            except Exception as exc:  # noqa: BLE001 - recover pending jobs after a temporary DB failure.
                logger.warning("research_dispatch_failed error_class=%s", type(exc).__name__)
            await asyncio.sleep(0.75)
