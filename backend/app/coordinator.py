"""HomeMatch's deterministic F01 -> snapshot -> P02 coordinator.

Callers hold the account lock. The job is the operation receipt and the only queue.
Wire deliveries are aliases, never another authority to issue the effect.
"""

import time
from dataclasses import dataclass

from sqlalchemy import select, update

from .db import ResearchBinding, ResearchJob, Run, Snapshot, uid
from .preferences import fingerprint
from .research_runtime import LIMITS, MODEL_LIMIT, configured_engine

ACTIVE = {"QUEUED", "READING"}
JOB_DEADLINE = 120


class ResearchError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.http_status, self.code = status, code


def conflict():
    return ResearchError(409, "REQUEST_CONFLICT", "Mã yêu cầu đã được dùng cho lượt tìm khác.")


@dataclass(frozen=True)
class SearchIntent:
    """Trusted local data. None of these fields is parsed from a model tool call."""

    origin: str
    inputs: dict
    trial: tuple[str, int] | None = None
    refresh: str | None = None

    def signature(self, search, versions):
        # A trial is bound to the server's original offer, not today's regenerated options.
        action = self.trial or self.refresh
        return fingerprint([search, self.kind, {} if self.trial else self.inputs, versions, action])

    @property
    def kind(self):
        if self.trial:
            return "TRIAL"
        if self.refresh:
            return "REFRESH"
        return self.origin if self.origin in {"LEGACY", "PILOT"} else "SEARCH"


def check_path(steps):
    # A closed set of dependencies. No model-supplied successor or recursive dispatch.
    required = {"F01": None, "SNAPSHOT": None, "F02": "SNAPSHOT"}
    if not isinstance(steps, list) or not all(isinstance(step, str) for step in steps):
        raise ResearchError(409, "INVALID_PLAN", "Chuỗi xử lý không hợp lệ.")
    seen = set()
    for step in steps:
        if step not in required or step in seen or (required[step] and required[step] not in seen):
            raise ResearchError(409, "INVALID_PLAN", "Chuỗi xử lý không hợp lệ.")
        seen.add(step)
    if tuple(steps) not in (("F01", "SNAPSHOT", "F02"), ("SNAPSHOT", "F02")):
        raise ResearchError(409, "INVALID_PLAN", "Chuỗi xử lý không hợp lệ.")


def snapshot_digest(snapshot, inputs):
    return fingerprint([snapshot.owner_id, snapshot.search_id, snapshot.document, inputs])


def initial_execution(snapshot, intent, *, chat):
    steps = ["F01", "SNAPSHOT", "F02"] if chat else ["SNAPSHOT", "F02"]
    check_path(steps)
    return {
        "path": steps,
        "next": "CLAIM",
        "action": intent.kind,
        "snapshot_digest": snapshot_digest(snapshot, intent.inputs),
        "limits": {**LIMITS, "model": MODEL_LIMIT},
        "spent": dict.fromkeys((*LIMITS, "model"), 0),
        "interrupted": 0,
    }


class HomeMatchCoordinator:
    def __init__(self, research):
        self.research = research

    @staticmethod
    def claim_turn(db, run_id, *, attached_listing_id: str | None = None):
        # Compare-and-set before any external I/O, even if two replicas notice
        # the same orphaned acceptance. Never restart a dispatched model call.
        next_exec = {"next": "DECIDE"}
        if attached_listing_id:
            next_exec["attached_listing_id"] = attached_listing_id
        return (
            db.execute(
                update(Run)
                .where(
                    Run.id == run_id,
                    Run.status == "RUNNING",
                    Run.cancelled.is_(False),
                    Run.deadline > time.time(),
                    Run.execution["next"].as_string() == "F01",
                )
                .values(execution=next_exec)
                .execution_options(synchronize_session=False)
            ).rowcount
            == 1
        )

    @staticmethod
    async def call_preference(turn, operation, name, arguments):
        if name not in {"get_preferences", "update_preferences"}:
            raise ResearchError(403, "FORBIDDEN", "Không có quyền gọi công cụ.")
        turn.runtime.progress(
            turn,
            checkpoint={
                "next": "MCP",
                "tool": name,
                "operation_id": operation,
                "payload": fingerprint(arguments),
            },
        )
        return await turn.runtime.mcp.call(
            turn.run_id, operation, name, arguments, turn.remaining()
        )

    def handoff(self, db, run, snapshot, *, origin, trial, trial_inputs):
        if run.cancelled or run.status != "RUNNING" or time.time() >= run.deadline:
            raise ResearchError(409, "RUN_CLOSED", "Lượt chat đã kết thúc.")
        original = db.get(Run, origin)
        if not original or original.owner_id != run.owner_id or original.thread_id != run.thread_id:
            raise conflict()
        root = original.request_id
        follow_up = run.request_id != root
        if follow_up and (
            self.by_root(db, run.owner_id, run.request_id)
            or db.get(ResearchBinding, (run.owner_id, run.request_id))
            or run.request_id == run.id
        ):
            raise conflict()
        receipt = self.research.a2a.enqueue_chat(
            db, run, snapshot, root=root, trial=trial, trial_inputs=trial_inputs
        )
        if follow_up:
            db.add(
                ResearchBinding(
                    owner_id=run.owner_id,
                    message_id=run.request_id,
                    job_id=receipt["id"],
                    snapshot_id=snapshot.id,
                    is_root=True,
                )
            )
            db.flush()
        return receipt

    @staticmethod
    def by_root(db, owner, root):
        aliases = select(ResearchBinding.job_id).where(
            ResearchBinding.owner_id == owner,
            ResearchBinding.message_id == root,
            ResearchBinding.is_root.is_(True),
        )
        return db.scalar(
            select(ResearchJob).where(
                ResearchJob.owner_id == owner,
                (ResearchJob.request_id == root) | ResearchJob.id.in_(aliases),
            )
        )

    def existing(self, db, owner, root, search, expected, intent):
        job = self.by_root(db, owner, root)
        if not job:
            if db.get(ResearchBinding, (owner, root)):
                raise conflict()
            return None
        signature = intent.signature(search, expected)
        if not job.execution.get("snapshot_digest"):
            # Jobs created before M1a have a transport-specific fingerprint.
            if (
                job.origin in {"CHAT", "A2A"}
                and intent.kind == "SEARCH"
                and job.search_id == search
                and job.versions == expected
                and job.inputs == intent.inputs
            ):
                return job
            signature = fingerprint(
                [
                    search,
                    intent.origin,
                    None if intent.trial else intent.inputs,
                    expected,
                    intent.trial or intent.refresh,
                ]
            )
        if job.search_id != search or job.fingerprint != signature:
            raise conflict()
        return job

    def accept(
        self,
        db,
        owner,
        message_id,
        snapshot,
        expected,
        *,
        operation_id=None,
        run_id=None,
        intent=None,
    ):
        if snapshot.owner_id != owner or not self.research.preferences.owned_search(
            db, owner, snapshot.search_id
        ):
            raise ResearchError(403, "FORBIDDEN", "Không có quyền đọc hồ sơ.")
        current = self.research.profile(db, owner, snapshot.search_id)
        versions = current["versions"]
        if expected != snapshot.document["versions"]:
            raise ResearchError(409, "VERSION_CONFLICT", "Phiên bản không khớp bản chụp.")
        binding = db.get(ResearchBinding, (owner, message_id))
        if binding:
            job = self.research.owned(db, owner, binding.job_id)
            if (
                binding.snapshot_id != snapshot.id
                or (
                    job.execution.get("snapshot_digest")
                    and job.execution["snapshot_digest"] != snapshot_digest(snapshot, job.inputs)
                )
                or (
                    operation_id
                    and operation_id != job.request_id
                    and self.by_root(db, owner, operation_id) is not job
                )
                or job.versions != expected
                or job.search_id != snapshot.search_id
                or (intent and job.fingerprint != intent.signature(snapshot.search_id, expected))
            ):
                raise conflict()
            return self.research.reconciled_receipt(job, versions)

        root = operation_id or message_id
        intent = intent or SearchIntent("A2A", {})
        if root != message_id and self.by_root(db, owner, message_id):
            raise conflict()
        job = self.by_root(db, owner, root)
        if job and not job.execution.get("snapshot_digest"):
            if (
                job.origin not in {"CHAT", "A2A"}
                or job.snapshot_id != snapshot.id
                or job.inputs != intent.inputs
                or job.versions != expected
            ):
                raise conflict()
            # The legacy receipt still needs a durable binding for this new delivery.
        elif job:
            if (
                job.execution["snapshot_digest"] != snapshot_digest(snapshot, job.inputs)
                or job.fingerprint != intent.signature(snapshot.search_id, expected)
                or job.versions != expected
            ):
                raise conflict()
            if (
                job.snapshot_id != snapshot.id
                and not run_id
                and not db.scalar(
                    select(ResearchBinding.job_id).where(
                        ResearchBinding.owner_id == owner,
                        ResearchBinding.job_id == job.id,
                        ResearchBinding.snapshot_id == snapshot.id,
                    )
                )
            ):
                raise conflict()
            if run_id and job.run_id not in (None, run_id):
                raise conflict()
            if run_id:
                job.run_id = run_id
        else:
            if db.get(ResearchBinding, (owner, root)):
                raise conflict()
            if expected != versions or snapshot.document != current:
                raise ResearchError(409, "VERSION_CONFLICT", "Hồ sơ đã thay đổi trước khi tìm.")
            self.research.check_capacity(db, owner)
            job = ResearchJob(
                id=run_id or uid(),
                owner_id=owner,
                search_id=snapshot.search_id,
                run_id=run_id,
                snapshot_id=snapshot.id,
                versions=expected,
                request_id=root,
                inputs=intent.inputs,
                fingerprint=intent.signature(snapshot.search_id, expected),
                origin=intent.origin,
                execution=initial_execution(snapshot, intent, chat=bool(run_id)),
                report={"engine": configured_engine()},
                deadline=time.time() + JOB_DEADLINE,
            )
            db.add(job)
            db.flush()
        db.add(
            ResearchBinding(
                owner_id=owner, message_id=message_id, job_id=job.id, snapshot_id=snapshot.id
            )
        )
        db.flush()
        return self.research.reconciled_receipt(job, versions)

    def submit(self, db, owner, request_id, expected, *, search_id, inputs, origin, refresh, trial):
        if trial and refresh:
            raise conflict()
        if trial or refresh:
            source = self.research.owned(db, owner, trial[0] if trial else refresh)
            search_id = source.search_id
            if trial:
                origin = "TRIAL"
            else:
                inputs = source.inputs
                origin = source.origin if source.origin != "CHAT" else "REFRESH"
                if "trial_changes" in inputs:
                    origin, inputs = "REFRESH", {}
        if not self.research.preferences.owned_search(db, owner, search_id):
            raise ResearchError(403, "FORBIDDEN", "Không có quyền đọc hồ sơ.")
        profile = self.research.profile(db, owner, search_id)
        versions = profile["versions"]
        intent = SearchIntent(origin, inputs or {}, trial, refresh)
        existing = self.existing(
            db, owner, request_id, search_id, expected if expected is not None else versions, intent
        )
        if existing:
            return self.research.reconciled_receipt(existing, versions)
        if expected is not None and expected != versions:
            raise ResearchError(409, "VERSION_CONFLICT", "Hồ sơ đã thay đổi trước khi tìm.")
        if trial:
            intent = SearchIntent(
                origin, self.research.trial_inputs(source, profile, trial[1]), trial
            )
        snapshot = Snapshot(id=uid(), owner_id=owner, search_id=search_id, document=profile)
        db.add(snapshot)
        return self.research.a2a.enqueue(db, owner, request_id, snapshot, intent=intent)
