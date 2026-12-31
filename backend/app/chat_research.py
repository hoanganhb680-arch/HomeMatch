"""Consume committed chat handoffs. Only source queries run outside the account lock."""

import asyncio
import logging
import time
from datetime import UTC, datetime

from fastapi.encoders import jsonable_encoder
from sqlalchemy import and_, func, or_, select, text, update

from .coordinator import (
    ACTIVE,
    HomeMatchCoordinator,
    ResearchError,
    SearchIntent,
    check_path,
    snapshot_digest,
)
from .db import ResearchJob, Run, Snapshot, lock_account, uid
from .domain import budget_basis
from .elicitation import Update
from .preferences import fingerprint
from .research_a2a import ResearchA2A
from .research_local import local_pool
from .research_pilot import discover
from .research_plan import compile_search
from .research_reassessment import eligible_report, reassess
from .research_runtime import (
    JobResearchHooks,
    activity,
    decision_support,
    evidence_version,
)

logger = logging.getLogger(__name__)
REPORT_TTL = 24 * 3600
READ_TIMEOUT = 45
MAX_READERS = 2
_ADVANCE_QUEUE = object()


PUBLIC_REPORT_FIELDS = frozenset(
    {
        "engine",
        "area",
        "max_rent_vnd",
        "min_floor_area_m2",
        "leads",
        "uncertain",
        "sources",
        "unverified_conditions",
        "condition_details",
        "portal_pages",
        "checked_at",
        "remaining_by_source",
        "incomplete",
        "stop_reason",
        "activity",
        "summary",
        "decision",
        "schema_version",
    }
)


def visible_research(job, current_versions):
    status = job.status
    if job.expires_at is not None and job.expires_at <= time.time():
        status = "EXPIRED"
    elif status in ACTIVE | {"COMPLETED", "FAILED"} and job.versions != current_versions:
        status = "STALE"
    if status == "READING":
        view = {k: job.report[k] for k in ("engine", "progress", "partial") if k in job.report}
        if "partial" in view:
            view["partial"] = {
                k: v for k, v in view["partial"].items() if k in PUBLIC_REPORT_FIELDS
            }
        if view.get("engine") == "baseline":
            view.pop("engine")
        if "publisher_actions" in job.report:
            view["activity"] = activity(job.report["publisher_actions"])
        return dict(view, status=status)
    if status == "QUEUED":
        engine = job.report.get("engine", "baseline")
        return {"status": status} if engine == "baseline" else {"status": status, "engine": engine}
    visible = job.report if status in {"COMPLETED", "FAILED"} else {}
    view = {k: v for k, v in visible.items() if k in PUBLIC_REPORT_FIELDS}
    options = visible.get("audit", {}).get("region_options")
    if status == "COMPLETED" and options:
        view["region_options"] = options
    return dict(view, status=status)


def search_inputs(profile):
    plan = compile_search(profile, "CHAT", {})
    return plan.query, plan.ceiling


def interrupt_search(state):
    pending = state.get("pending_search")
    return dict(state, pending_search=dict(pending, interrupted=True)) if pending else state


def search_reply(reply, status):
    # Keep the model's answer and let the server describe the research transition.
    return f"{reply.reply_text} {status}"


def resolve_search_turn(state, reply, profile, run_id, *, question_proposed=False):
    """Apply the model's decision. Profile fields are only used to describe the launch."""
    previous = state.get("pending_search")
    pending = dict(previous) if previous else None
    directive = reply.user_directive
    kind = directive.kind if directive else None
    if kind == "DEFER_SEARCH":
        return (
            reply.model_copy(
                update={
                    "reply_text": search_reply(reply, "Mình sẽ chờ bạn nhắn khi muốn tìm tiếp."),
                }
            ),
            None,
            None,
        )
    active = pending and not pending.get("interrupted")
    if kind == "REQUEST_SEARCH":
        if not active:
            pending = {"request_run_id": run_id}
    elif kind != "HANDOFF" and not (kind == "CONTINUE_SEARCH" and active):
        return reply, pending, None
    if kind == "REQUEST_SEARCH" or (
        kind == "CONTINUE_SEARCH" and (reply.questions or question_proposed)
    ):
        if not reply.questions:
            # A suppressed question cannot grant permission to search or leave
            # an invisible wait. A fresh, explicit handoff can resume normally.
            pending.pop("waiting_for", None)
            if question_proposed:
                pending["interrupted"] = True
            # A renter can ask us to wait without asking for a follow-up question.
            status = "Mình chưa bắt đầu tìm. Khi muốn dùng hồ sơ hiện có, bạn cứ nhắn tìm ngay."
            return (
                reply.model_copy(update={"reply_text": search_reply(reply, status)}),
                pending,
                None,
            )
        if reply.question_fields:
            pending["waiting_for"] = reply.question_fields[0]
        else:
            pending.pop("waiting_for", None)
        return reply, pending, None
    # A fresh explicit handoff never reuses an interrupted request's ID.
    origin = pending["request_run_id"] if active else run_id
    area, ceiling = search_inputs(profile)
    place = f" ở {area}" if area else ""
    scope = budget_basis(profile["profile"]["items"], "budget.max")
    label = {"TOTAL_COST": "tổng chi phí", "RENT_ONLY": "tiền thuê"}.get(scope, "ngân sách")
    budget = (
        f" với {label} tối đa " + f"{ceiling:,}".replace(",", ".") + " ₫/tháng"
        if ceiling is not None
        else ""
    )
    answer = reply.model_copy(
        update={
            "reply_text": search_reply(reply, f"Mình bắt đầu tìm tin thuê{place}{budget}."),
            # The finalizer owns dialogue state on dispatch, independently of profile completeness.
            "elicitation_update": Update(),
        }
    )
    return answer, None, origin


class ChatResearch:
    def __init__(self, sessions, preferences):
        self.sessions = sessions
        self.preferences = preferences
        self.coordinator = HomeMatchCoordinator(self)
        self.a2a = ResearchA2A(self)

    def profile(self, db, owner, search_id):
        return self.preferences.snapshot(self.preferences.rows(db, owner, search_id))

    def owned(self, db, owner, job_id):
        job = db.scalar(
            select(ResearchJob).where(ResearchJob.id == job_id, ResearchJob.owner_id == owner)
        )
        if job is None:
            raise ResearchError(403, "FORBIDDEN", "Không có quyền truy cập lượt tìm này.")
        return job

    def check_capacity(self, db, owner):
        queued = db.scalar(
            select(func.count())
            .select_from(ResearchJob)
            .where(
                ResearchJob.owner_id == owner,
                ResearchJob.status.in_(ACTIVE),
                ResearchJob.deadline > time.time(),
            )
        )
        if queued >= 4:
            raise ResearchError(
                429, "QUEUE_FULL", "Bạn đang có nhiều lượt tìm. Hãy chờ hoặc dừng một lượt."
            )

    @staticmethod
    def trial_inputs(source, profile, index):
        choices = source.report.get("decision", {}).get("alternatives", [])
        if (
            not decision_support()
            or source.status != "COMPLETED"
            or not source.expires_at
            or source.expires_at <= time.time()
            or source.versions != profile["versions"]
            or type(index) is not int
            or not 0 <= index < len(choices)
            or source.report.get("evidence_policy") != evidence_version()
        ):
            raise ResearchError(409, "INVALID_TRIAL", "Phương án không còn hiệu lực.")
        base = compile_search(profile, source.origin, source.inputs)
        if fingerprint(base.document) != source.report.get("input_digest"):
            raise ResearchError(409, "STALE", "Điều kiện gốc đã thay đổi.")
        from .research_options import compose_trial

        try:
            changes = compose_trial(
                base.document, source.inputs.get("trial_changes", {}), choices[index]["changes"]
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ResearchError(409, "INVALID_TRIAL", "Phương án không còn hợp lệ.") from exc
        return {**source.inputs, "trial_changes": changes}

    def latest_trials(self, db, owner, thread, profile):
        job = db.scalar(
            select(ResearchJob)
            .join(Run, Run.id == ResearchJob.run_id)
            .where(
                ResearchJob.search_id == thread.search_id,
                ResearchJob.owner_id == owner,
                Run.thread_id == thread.id,
                Run.owner_id == owner,
            )
            .order_by(ResearchJob.created_at.desc(), ResearchJob.id.desc())
            .limit(1)
        )
        if job is not None:
            try:
                self.trial_inputs(job, profile, 0)
            except ResearchError:
                return None, []
            return job.id, [
                {k: option[k] for k in ("changes", "units", "offers")}
                for option in job.report["decision"]["alternatives"]
            ]
        return None, []

    def submit_snapshot(
        self,
        db,
        owner,
        request_id,
        snapshot,
        expected,
        *,
        run_id=None,
        trial_inputs=None,
        operation_id=None,
        intent=None,
    ):
        if intent is None and (run_id or trial_inputs):
            intent = SearchIntent("CHAT" if run_id else "A2A", trial_inputs or {})
        return self.coordinator.accept(
            db,
            owner,
            request_id,
            snapshot,
            expected,
            run_id=run_id,
            operation_id=operation_id,
            intent=intent,
        )

    def receipt(self, job, current_versions, *, details=True):
        view = visible_research(job, current_versions)
        receipt = {
            "id": job.id,
            "origin": job.origin,
            "search_id": job.search_id,
            "created_at": job.created_at,
            "status": view.pop("status"),
            "versions": job.versions,
            "inputs": job.inputs,
            "expires_at": job.expires_at,
        }
        if details and receipt["status"] == "STALE" and eligible_report(job, time.time()):
            receipt["can_reassess"] = True
        if "engine" in view:
            receipt["engine"] = view["engine"]
        if details and receipt["status"] in ACTIVE:
            receipt.update({k: view[k] for k in ("progress", "activity", "partial") if k in view})
        elif details and view:
            receipt["report"] = view
        return receipt

    def submit(
        self,
        owner,
        request_id,
        expected,
        *,
        search_id=None,
        inputs=None,
        origin="FORM",
        refresh=None,
        trial: tuple[str, int] | None = None,
    ):
        with self.sessions.begin() as db:
            lock_account(db, owner)
            return self.coordinator.submit(
                db,
                owner,
                request_id,
                expected,
                search_id=search_id,
                inputs=inputs,
                origin=origin,
                refresh=refresh,
                trial=trial,
            )

    def waiting(self, owner, job_id):
        # Only a hint to keep waiting. Always recheck under the account lock
        # before publishing a result, cancellation or a terminal transition.
        with self.sessions() as db:
            row = db.execute(
                select(ResearchJob.search_id, ResearchJob.versions).where(
                    ResearchJob.owner_id == owner,
                    ResearchJob.id == job_id,
                    ResearchJob.status.in_(ACTIVE),
                    ResearchJob.deadline > time.time(),
                )
            ).first()
            return (
                row is not None
                and self.profile(db, owner, row.search_id)["versions"] == row.versions
            )

    def by_request(self, owner, search_id, request_id):
        with self.sessions.begin() as db:
            lock_account(db, owner)
            job = self.coordinator.by_root(db, owner, request_id)
            if (
                job is None
                or job.search_id != search_id
                or not self.preferences.owned_search(db, owner, search_id)
            ):
                raise ResearchError(404, "NOT_FOUND", "Chưa tìm thấy lượt tìm này.")
            versions = self.profile(db, owner, search_id)["versions"]
            return self.reconciled_receipt(job, versions)

    def reconciled_receipt(self, job, versions):
        """The account lock is held by the caller, including on redelivery."""
        self.close_if_invalid(job, versions)
        return self.receipt(job, versions)

    def get(self, owner, job_id, *, cancel=False, require_active=False):
        error = None
        with self.sessions.begin() as db:
            lock_account(db, owner)
            job = self.owned(db, owner, job_id)
            versions = self.profile(db, owner, job.search_id)["versions"]
            self.close_if_invalid(job, versions)
            if require_active:
                visible = visible_research(job, versions)["status"]
                if visible in {"STALE", "EXPIRED"}:
                    error = ResearchError(404, "FORBIDDEN", "Task not found")
                elif visible not in ACTIVE:
                    error = ResearchError(409, "NOT_CANCELABLE", "Task is no longer cancelable")
            if cancel and job.status in ACTIVE:
                self.finish(job, "CANCELLED")
            if not error:
                return self.receipt(job, versions)
        # An unsuccessful cancellation must not roll back deadline reconciliation.
        raise error

    def reassess(self, owner, job_id, expected):
        with self.sessions.begin() as db:
            lock_account(db, owner)
            job = self.owned(db, owner, job_id)
            profile = self.profile(db, owner, job.search_id)
            if profile["versions"] != expected:
                raise ResearchError(409, "VERSION_CONFLICT", "Hồ sơ đã thay đổi.")
            result = reassess(job, db.get(Snapshot, job.snapshot_id), profile, REPORT_TTL)
            if result is None:
                raise ResearchError(409, "EVIDENCE_UNAVAILABLE", "Cần đọc lại nguồn tin.")
            return result

    def history(self, owner, search_id, *, before=None):
        with self.sessions() as db:
            if not self.preferences.owned_search(db, owner, search_id):
                raise ResearchError(403, "FORBIDDEN", "Không có quyền đọc hồ sơ.")
            versions = self.profile(db, owner, search_id)["versions"]
            query = select(ResearchJob).where(
                ResearchJob.owner_id == owner, ResearchJob.search_id == search_id
            )
            if before:
                cursor = self.owned(db, owner, before)
                if cursor.search_id != search_id:
                    raise ResearchError(403, "FORBIDDEN", "Lượt tìm thuộc đợt tìm nhà khác.")
                query = query.where(
                    or_(
                        ResearchJob.created_at < cursor.created_at,
                        and_(
                            ResearchJob.created_at == cursor.created_at, ResearchJob.id < cursor.id
                        ),
                    )
                )
            rows = list(
                db.scalars(
                    query.order_by(ResearchJob.created_at.desc(), ResearchJob.id.desc()).limit(21)
                )
            )
            return {
                "jobs": [self.receipt(row, versions, details=False) for row in rows[:20]],
                "next": rows[19].id if len(rows) > 20 else None,
            }

    @staticmethod
    def valid_snapshot(db, job):
        snapshot = db.get(Snapshot, job.snapshot_id)
        expected = job.execution.get("snapshot_digest")
        if expected:
            try:
                check_path(job.execution.get("path"))
            except ResearchError:
                return False
            if job.execution.get("next") != ("READ" if job.status == "READING" else "CLAIM"):
                return False
        return bool(
            snapshot
            and snapshot.owner_id == job.owner_id
            and snapshot.search_id == job.search_id
            and snapshot.document.get("versions") == job.versions
            and (not expected or expected == snapshot_digest(snapshot, job.inputs))
        )

    @staticmethod
    def interrupt_attempts(job):
        report = dict(job.report)
        for key in ("publisher_actions", "model_actions"):
            if key in report:
                report[key] = [
                    dict(a, status="INTERRUPTED") if a["status"] == "STARTED" else a
                    for a in report[key]
                ]
        job.report = report
        job.execution = dict(
            job.execution,
            interrupted=sum(
                a["status"] == "INTERRUPTED"
                for key in ("publisher_actions", "model_actions")
                for a in report.get(key, ())
            ),
        )

    @staticmethod
    def finish(job, status, report=None, expires_at=None):
        if job.status not in ACTIVE:
            return
        ChatResearch.interrupt_attempts(job)
        job.execution = dict(
            job.execution,
            next="CLOSED",
            receipt={
                "status": status,
                "job_id": job.id,
                "versions": job.versions,
                "complete": status == "COMPLETED" and not (report or {}).get("incomplete", False),
            },
        )
        if report is None and job.report.get("publisher_actions"):
            # Keep only aggregate spend after cancellation or invalidation.
            report = {
                "engine": job.report.get("engine"),
                "activity": activity(job.report["publisher_actions"]),
            }
        if report:
            # No calls can still belong to a terminal lease. Preserve their charge.
            for key in ("publisher_actions", "model_actions"):
                if key in report:
                    report[key] = [
                        dict(a, status="INTERRUPTED") if a["status"] == "STARTED" else a
                        for a in report[key]
                    ]
        job.status, job.report, job.expires_at = status, report or {}, expires_at
        job.lease = job.lease_until = None

    def close_if_invalid(self, job, versions):
        """Account lock held. Version invalidation always takes precedence over partials."""
        if job.status not in ACTIVE:
            return False
        if job.versions != versions:
            self.finish(job, "STALE")
        elif job.attempts and job.report.get("read_policy") != evidence_version():
            # Never blend a partial inventory or receipts across worker rollouts.
            self.finish(job, "FAILED")
        elif job.deadline <= time.time():
            self.finish_interrupted(job, reason="DEADLINE")
        else:
            return False
        return True

    def finish_interrupted(self, job, *, reason=None):
        # Partial evidence predates recovery. A sleeping host must not refresh its TTL.
        expires_at = job.created_at + REPORT_TTL
        if expires_at <= time.time():
            self.finish(job, "EXPIRED", {})
            return
        partial = job.report.get("partial", {})
        status = (
            "COMPLETED"
            if any(
                s.get("status") in {"OK", "PARTIAL"} and s.get("read") is not None
                for s in partial.get("sources", [])
            )
            else "FAILED"
        )
        actions = job.report.get("publisher_actions", [])
        report = dict(
            partial,
            model_actions=job.report.get("model_actions", []),
            incomplete=True,
            engine=job.report.get("engine", "baseline"),
            publisher_actions=actions,
            activity=activity(actions),
        )
        if reason:
            report["stop_reason"] = reason
        self.finish(job, status, report, expires_at)

    def claim(self, job_id=None):
        now = time.time()
        with self.sessions.begin() as db:
            db.execute(
                update(ResearchJob)
                .where(ResearchJob.expires_at <= now)
                .values(status="EXPIRED", report={}, expires_at=None)
            )
        with self.sessions.begin() as db:
            if db.bind.dialect.name == "postgresql":
                # Serialize the brief admission transaction across API replicas.
                db.execute(text("SELECT pg_advisory_xact_lock(639142075071)"))
            active = db.scalar(
                select(func.count())
                .select_from(ResearchJob)
                .where(
                    ResearchJob.status == "READING",
                    ResearchJob.lease_until > now,
                    ResearchJob.deadline > now,
                )
            )
            if active >= MAX_READERS:
                return None
            ready = or_(
                ResearchJob.status == "QUEUED",
                and_(
                    ResearchJob.status == "READING",
                    or_(ResearchJob.lease_until <= now, ResearchJob.deadline <= now),
                ),
            )
            query = select(ResearchJob.owner_id, ResearchJob.id).where(ready)
            if job_id:
                query = query.where(ResearchJob.id == job_id)
            query = query.order_by(ResearchJob.created_at, ResearchJob.id).limit(1)
            if db.bind is not None and db.bind.dialect.name == "postgresql":
                query = query.with_for_update(skip_locked=True)
            selected = db.execute(query).first()
            if not selected:
                return None
            owner, selected_id = selected
            lock_account(db, owner)
            job = db.scalar(select(ResearchJob).where(ResearchJob.id == selected_id, ready))
            if job is None:
                return None
            # An invalidated head is progress, not an empty queue. Release
            # its account lock before admitting work for a different owner.
            now = time.time()
            discarded = _ADVANCE_QUEUE if job_id is None else None
            snapshot = db.get(Snapshot, job.snapshot_id)
            if not self.valid_snapshot(db, job) or job.execution.get("next") == "CLOSED":
                self.finish(job, "FAILED")
                return discarded
            if self.close_if_invalid(job, self.profile(db, owner, job.search_id)["versions"]):
                return discarded
            plan = compile_search(snapshot.document, job.origin, job.inputs)
            area, ceiling, document = plan.query, plan.ceiling, plan.document
            engine = job.report.get("engine", "baseline")
            until = min(
                job.deadline,
                job.report.get("read_until", now + READ_TIMEOUT),
                job.execution.get("read_until", job.deadline),
            )
            if until <= now or job.attempts >= 2:
                self.finish_interrupted(job, reason="DEADLINE" if until <= now else "RETRY_LIMIT")
                return discarded
            if job.attempts:
                self.interrupt_attempts(job)
            job.execution = dict(job.execution, next="READ", read_until=until)
            job.status, job.lease = "READING", uid()
            job.lease_until = now + 8
            job.report = dict(
                job.report, engine=engine, read_until=until, read_policy=evidence_version()
            )
            job.attempts += 1
            return job.id, owner, job.lease, until, ceiling, area, engine, document

    def owns_read(self, job_id, owner, token):
        with self.sessions() as db:
            return (
                db.scalar(
                    select(ResearchJob.id).where(
                        ResearchJob.id == job_id,
                        ResearchJob.owner_id == owner,
                        ResearchJob.lease == token,
                        ResearchJob.lease_until > time.time(),
                    )
                )
                is not None
            )

    async def process_one(self, job_id=None):
        claim = self.claim(job_id)
        while claim is _ADVANCE_QUEUE:
            # Yield between admissions so a backlog cannot starve cancellation.
            await asyncio.sleep(0)
            claim = self.claim(job_id)
        if claim is None:
            return False
        job_id, owner, token, deadline, ceiling, area, engine, document = claim
        hooks = JobResearchHooks(self, job_id, owner, token, read_deadline=deadline)

        def source_finished(source):
            with hooks.locked() as job:
                progress = [
                    s for s in job.report.get("progress", []) if s["name"] != source["name"]
                ]
                job.report = dict(job.report, progress=[*progress, source])

        read = asyncio.create_task(
            discover(
                ceiling,
                area,
                document=document,
                on_source=source_finished,
                engine=engine,
                hooks=hooks,
            )
        )
        report, expires = {}, None
        try:
            async with asyncio.timeout(min(READ_TIMEOUT, max(0, deadline - time.time()))):
                last_heartbeat = time.monotonic()
                while not read.done():
                    await asyncio.wait({read}, timeout=0.35)
                    if time.monotonic() - last_heartbeat >= 2 and not read.done():
                        with hooks.locked() as job:
                            job.lease_until = time.time() + 8
                        last_heartbeat = time.monotonic()
                    if not read.done() and not self.owns_read(job_id, owner, token):
                        return True
                found = read.result()
                publisher_read = any(
                    source["status"] in {"OK", "PARTIAL"} and source.get("read") is not None
                    for source in found["sources"]
                )
                status = "COMPLETED" if publisher_read else "FAILED"
                checked = found.get("checked_at") or datetime.now(UTC)
                expires = min(time.time(), checked.timestamp()) + REPORT_TTL
                report = jsonable_encoder(
                    {
                        "max_rent_vnd": ceiling,
                        "area": area or "",
                        "uncertain": [],
                        "checked_at": checked,
                        **found,
                    }
                )
        except Exception as exc:  # noqa: BLE001 - finalize failed source reads.
            logger.warning("research_read_failed error_class=%s", type(exc).__name__)
            status = "FAILED"
        finally:
            if not read.done():
                read.cancel()
            await asyncio.gather(read, return_exceptions=True)
        completed_report = None
        with self.sessions.begin() as db:
            lock_account(db, owner)
            job = self.owned(db, owner, job_id)
            if job.lease == token and job.lease_until > time.time():
                if self.close_if_invalid(job, self.profile(db, owner, job.search_id)["versions"]):
                    return True
                if not self.valid_snapshot(db, job):
                    self.finish(job, "FAILED")
                elif time.time() >= deadline:
                    self.finish_interrupted(job, reason="DEADLINE")
                elif expires is not None and expires <= time.time():
                    self.finish(job, "EXPIRED")
                else:
                    actions = job.report.get("publisher_actions", [])
                    if status == "FAILED" and not report:
                        self.finish_interrupted(job)
                        return True
                    report.update(
                        engine=engine, publisher_actions=actions, activity=activity(actions)
                    )
                    if job.report.get("model_actions"):
                        report["model_actions"] = job.report["model_actions"]
                    if status == "COMPLETED" and report.get("schema_version") == 2:
                        report.update(
                            evidence_policy=job.report["read_policy"],
                            input_digest=fingerprint(document),
                        )
                    expires = expires or time.time() + REPORT_TTL
                    self.finish(job, status, report, expires)
                    if status == "COMPLETED":
                        completed_report = report
        if completed_report and getattr(self, "on_report_completed", None):
            try:
                self.on_report_completed(completed_report)
            except Exception as exc:  # noqa: BLE001 - catalog harvest never affects research jobs.
                logger.warning("catalog_harvest_failed error_class=%s", type(exc).__name__)
        return True

    async def serve(self):
        async with local_pool(), asyncio.TaskGroup() as readers:
            for _ in range(MAX_READERS):
                readers.create_task(self._read_loop())

    async def _read_loop(self):
        while True:
            try:
                if await self.process_one():
                    continue
            except Exception as exc:  # noqa: BLE001 - preserve dispatcher after transient failures.
                logger.warning("research_dispatch_failed error_class=%s", type(exc).__name__)
            await asyncio.sleep(0.75)
