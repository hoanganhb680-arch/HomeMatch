"""Bounded journal in the job's PostgreSQL JSONB; admission precedes external I/O."""

import os
import time
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum

import httpx
from fastapi.encoders import jsonable_encoder

from .db import lock_account

LIMITS = {"discovery": 8, "detail": 20}
MODEL_LIMIT = 3
MODEL_ATTEMPT_SECONDS = 7.0
LOCAL_INFERENCE_SECONDS = MODEL_LIMIT * 6.0
DECISION_REVISION = "decision-8"
ENGINES = {"baseline", "round_robin", "adaptive", "verified", "federated", "evidence", "normalized"}


class ReaderPolicy(StrEnum):
    """The deployed reader and its explicit comparison modes."""

    STANDARD = "standard"
    COMPACT = "compact"
    COVERAGE = "coverage"
    HYBRID = "hybrid"
    CORROBORATED = "corroborated"
    LINKED = "linked"

    @property
    def compact(self) -> bool:
        return self is not self.STANDARD

    @property
    def paged(self) -> bool:
        return self not in {self.STANDARD, self.COMPACT}

    @property
    def focused(self) -> bool:
        return self is self.HYBRID or self.cross_checks

    @property
    def cross_checks(self) -> bool:
        return self in {self.CORROBORATED, self.LINKED}

    @property
    def version(self) -> int:
        if self is self.LINKED:
            return 10
        return 7 if self is self.CORROBORATED else 6


def decision_support() -> bool:
    """Use the current policy by default. Keep v10 available for explicit rollback."""
    return os.getenv("F02_DECISION_SUPPORT", "1") == "1"


def decision_reader() -> bool:
    return decision_support() and os.getenv("F02_DECISION_READER", "1") == "1"


def decision_ranking() -> bool:
    return decision_support() and os.getenv("F02_DECISION_RANKING", "1") == "1"


def configured_reader() -> ReaderPolicy:
    return ReaderPolicy(os.getenv("F02_READER_POLICY") or ReaderPolicy.LINKED)


def reader_revision() -> str:
    """Optional content digest of the configured GGUF, never a machine path."""
    digest = os.getenv("F02_READER_SHA256", "").strip().lower()
    if digest and (len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
        raise ValueError("Invalid F02_READER_SHA256")
    return digest


def evidence_version() -> int | str:
    version = configured_reader().version
    if decision_support():
        return f"{DECISION_REVISION}:{int(decision_reader())}:{int(decision_ranking())}:{version}:{reader_revision()}"
    revision = reader_revision()
    return f"{version}:{revision}" if revision else version


def configured_engine():
    value = os.getenv("F02_RESEARCH_ENGINE", "normalized")
    if value not in ENGINES:
        raise ValueError("Invalid F02_RESEARCH_ENGINE")
    return value


class ResearchStopped(RuntimeError):
    pass


def inference_window(events: list[dict]) -> float:
    """Share local inference time across attempts, including failures and lost leases."""
    spent = sum(event.get("elapsed_ms", MODEL_ATTEMPT_SECONDS * 1000) for event in events) / 1000
    return min(MODEL_ATTEMPT_SECONDS, max(0, LOCAL_INFERENCE_SECONDS - spent))


def activity(actions):
    return {
        "attempted": len(actions),
        "completed": sum(a["status"] not in {"STARTED", "INTERRUPTED"} for a in actions),
        **{kind: sum(a["kind"] == kind for a in actions) for kind in LIMITS},
    }


@dataclass(frozen=True)
class ModelWindow:
    deadline: float


# Leave the journal a short window to close the attempt before the job loses ownership.
JOURNAL_RESERVE_SECONDS = 0.1


class JobResearchHooks:
    def __init__(self, service, job_id, owner, lease, *, read_deadline=None):
        self.read_deadline = read_deadline
        self.service, self.job_id, self.owner, self.lease = service, job_id, owner, lease

    @contextmanager
    def locked(self):
        with self.service.sessions.begin() as db:
            lock_account(db, self.owner)
            job = self.service.owned(db, self.owner, self.job_id)
            now = time.time()
            if (
                job.status != "READING"
                or job.lease != self.lease
                or job.lease_until <= now
                or min(job.deadline, job.report["read_until"]) <= now
                or self.service.profile(db, self.owner, job.search_id)["versions"] != job.versions
            ):
                raise ResearchStopped("job no longer owns this read")
            if not self.service.valid_snapshot(db, job):
                raise ResearchStopped("snapshot changed")
            yield job

    @staticmethod
    def charge(job, kind, observed, limit):
        execution = job.execution or {}
        spent = execution.get("spent", {})
        used = max(observed, spent.get(kind, 0))
        if used >= min(limit, execution.get("limits", {}).get(kind, limit)):
            return False
        job.execution = dict(execution, spent={**spent, kind: used + 1})
        return True

    def reserve(self, action):
        kind = action["kind"]
        with self.locked() as job:
            actions = job.report.get("publisher_actions", [])
            if not self.charge(job, kind, sum(a["kind"] == kind for a in actions), LIMITS[kind]):
                raise httpx.RequestError("job read budget exhausted")
            number = len(actions) + 1
            actions = [
                *actions,
                dict(action, sequence=number, status="STARTED", started=time.time()),
            ]
            job.report = dict(job.report, publisher_actions=actions)
            return number

    def complete(self, action, token):
        with self.locked() as job:
            actions = list(job.report["publisher_actions"])
            if type(token) is not int or not 1 <= token <= len(actions):
                raise ResearchStopped("unknown attempt")
            entry = actions[token - 1]
            if (
                entry["status"] != "STARTED"
                or action.get("status") in {None, "STARTED"}
                or any(
                    k in action and action[k] != entry.get(k) for k in ("kind", "operation", "url")
                )
            ):
                raise ResearchStopped("attempt already closed or mismatched")
            actions[token - 1] = dict(
                entry, status=action["status"], elapsed_ms=action.get("elapsed_ms")
            )
            job.report = dict(job.report, publisher_actions=actions)

    def reserve_model(self, task, key):
        with self.locked() as job:
            events = job.report.get("model_actions", [])
            if len(events) >= MODEL_LIMIT or any(e["key"] == key for e in events):
                return False
            # Reuse measured timings across worker restarts. Do not consume an attempt
            # when the last observed duration cannot fit in the original read window.
            previous = [
                e["elapsed_ms"] for e in events if e.get("task") == task and e.get("elapsed_ms")
            ]
            deadline = min(job.report["read_until"], job.deadline) - JOURNAL_RESERVE_SECONDS
            remaining = deadline - time.time()
            if remaining * 1000 <= max(previous, default=0) or not self.charge(
                job, "model", len(events), MODEL_LIMIT
            ):
                return False
            job.report = dict(
                job.report, model_actions=[*events, {"task": task, "key": key, "status": "STARTED"}]
            )
            return ModelWindow(deadline)

    def complete_model(self, event, receipt=None):
        with self.locked() as job:
            if not any(
                e["status"] == "STARTED"
                and e["key"] == event["key"]
                and e["task"] == event.get("task")
                for e in job.report.get("model_actions", ())
            ):
                raise ResearchStopped("model attempt is not active")
            if event.get("status") == "STARTED":
                event = dict(event, status="INTERRUPTED")
                receipt = None
            job.report = dict(
                job.report,
                model_receipts={
                    **job.report.get("model_receipts", {}),
                    **({event["key"]: receipt} if receipt else {}),
                },
                model_actions=[
                    event if e["key"] == event["key"] else e for e in job.report["model_actions"]
                ],
            )

    def previous_model_work(self):
        with self.locked() as job:
            return list(job.report.get("model_actions", ())), dict(
                job.report.get("model_receipts", {})
            )

    def cached(self, key):
        with self.locked() as job:
            return job.report.get("observations", {}).get(key)

    def checkpoint(self, key, observation):
        with self.locked() as job:
            cache = dict(job.report.get("observations", {}))
            cache[key] = jsonable_encoder(observation)
            job.report = dict(job.report, observations=cache)

    def partial(self, report):
        with self.locked() as job:
            job.report = dict(job.report, partial=jsonable_encoder(report))
