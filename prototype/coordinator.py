"""Executable M0.2 contract. Process-local, no production adapter or durable writes."""

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from uuid import uuid4


class Refused(ValueError):
    """Safe failure code, not raw provider text."""


def fingerprint(value):
    # Canonical numeric types are supplied by the typed adapter, not by text similarity.
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


@dataclass(frozen=True)
class Scope:
    owner: str
    context: str
    snapshot: str
    versions: tuple[int, int]
    epoch: int
    allowed: frozenset[str]
    targets: frozenset[str]


@dataclass(frozen=True)
class Step:
    key: str
    skill: str
    resource: str
    targets: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()
    # These keys are assigned by the coordinator, never the model.
    operation: str | None = None


@dataclass(frozen=True)
class Finding:
    resource: str
    targets: tuple[str, ...]
    facts: tuple[str, ...]
    complete: bool
    receipt: str | None = None


@dataclass
class Attempt:
    token: str
    signature: str
    state: str = "running"
    result: Finding | None = None
    subscribers: set[str] = field(default_factory=set)
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    work: asyncio.Task[None] | None = None


def ordered(steps: list[Step]):
    nodes = {s.key: s for s in steps}
    if (
        not steps
        or len(nodes) != len(steps)
        or any(dep not in nodes for s in steps for dep in s.needs)
    ):
        raise Refused("invalid_dependency")
    try:
        order = tuple(
            TopologicalSorter({k: s.needs for k, s in nodes.items()}).static_order()
        )
    except CycleError as exc:
        raise Refused("cycle") from exc
    paths = {}
    for k in order:
        step = nodes[k]
        ancestors = set().union(*(paths[d] for d in step.needs))
        goal = (step.skill, step.resource, step.targets)
        if goal in ancestors:
            raise Refused("repeated_goal")
        paths[k] = ancestors | {goal}
    return [nodes[k] for k in order]


class Harness:
    """One parent request. Transitions are atomic on a single event loop (no await inside)."""

    def __init__(self, scope: Scope, steps: int, deadline: float, clock=time.monotonic):
        self.scope, self.left, self.deadline, self.clock = scope, steps, deadline, clock
        self.attempts: dict[tuple[str, str], Attempt] = {}
        self.closed = False
        self.events: list[tuple[str, str]] = []
        self.evidence: set[tuple[str, tuple[str, ...], str]] = set()
        self.asked: set[str] = set()
        self.cancelled: set[str] = set()

    def guard(self, current: Scope):
        if self.closed or current != self.scope or self.clock() >= self.deadline:
            raise Refused("closed_or_stale")

    def spend(self, current: Scope):
        self.guard(current)
        if self.left <= 0:
            raise Refused("budget")
        self.left -= 1

    def ask(self, current: Scope, field_ref: str):
        self.spend(current)
        if field_ref in self.asked:
            raise Refused("already_asked")
        self.asked.add(field_ref)

    def reserve(self, current: Scope, step: Step):
        if step.key in self.cancelled:
            raise Refused("cancelled")
        self.spend(current)
        if (
            step.skill not in current.allowed
            or not set(step.targets) <= current.targets
        ):
            raise Refused("forbidden")
        signature = fingerprint((step.skill, step.resource, step.targets))
        key = ("effect", step.operation) if step.operation else ("read", signature)
        attempt = self.attempts.get(key)
        if attempt:
            if attempt.signature != signature:
                raise Refused("conflict")
            if attempt.state not in {"running", "committed"}:
                raise Refused(attempt.state)
            attempt.subscribers.add(step.key)
            self.events.append(("reuse", step.skill))
            return attempt, False
        attempt = Attempt(str(uuid4()), signature, subscribers={step.key})
        self.attempts[key] = attempt
        self.events.append(("dispatch", step.skill))
        return attempt, True

    def cancel_branch(self, key: str):
        self.cancelled.add(key)
        for (kind, _), attempt in self.attempts.items():
            attempt.subscribers.discard(key)
            if not attempt.subscribers and attempt.state == "running":
                attempt.state = "reconcile" if kind == "effect" else "cancelled"
                attempt.ready.set()
                if attempt.work is not None:
                    attempt.work.cancel()

    def settle(self, current: Scope, step: Step, token: str, result: Finding):
        self.guard(current)
        signature = fingerprint((step.skill, step.resource, step.targets))
        key = ("effect", step.operation) if step.operation else ("read", signature)
        attempt = self.attempts.get(key)
        if not attempt or attempt.token != token or attempt.signature != signature:
            raise Refused("lost_lease")
        if attempt.state == "committed" and attempt.result == result:
            return False
        if attempt.state != "running" or not attempt.subscribers:
            raise Refused("inactive")
        if (result.resource, result.targets) != (step.resource, step.targets) or (
            step.operation is not None and result.receipt != step.operation
        ):
            raise Refused("wrong_result")
        attempt.state, attempt.result = "committed", result
        attempt.ready.set()
        before = len(self.evidence)
        self.evidence.update(
            (step.resource, step.targets, fact) for fact in result.facts
        )
        self.events.append(("complete" if result.complete else "partial", step.skill))
        return len(self.evidence) > before

    def abandon(self, attempt: Attempt):
        if attempt.state == "running":
            attempt.state = "reconcile"
            attempt.ready.set()

    async def execute(
        self,
        steps: list[Step],
        current: Callable[[], Scope],
        invoke: Callable[[Step], Awaitable[Finding]],
    ):
        async def dispatch(step: Step, attempt: Attempt):
            try:
                self.guard(current())
                async with asyncio.timeout(self.deadline - self.clock()):
                    value = await invoke(step)
                self.settle(current(), step, attempt.token, value)
            finally:
                self.abandon(attempt)

        results: dict[str, Finding] = {}
        for step in ordered(steps):
            if step.key in self.cancelled or any(
                dep in self.cancelled or dep not in results or not results[dep].complete
                for dep in step.needs
            ):
                self.events.append(("blocked", step.skill))
                continue
            attempt, first = self.reserve(current(), step)
            if first:
                # The physical request belongs to the attempt, not its first subscriber.
                attempt.work = asyncio.create_task(dispatch(step, attempt))
            try:
                if attempt.work is not None:
                    await asyncio.shield(attempt.work)
                else:
                    # A caller can also reserve and settle an attempt directly.
                    async with asyncio.timeout(self.deadline - self.clock()):
                        await attempt.ready.wait()
            except asyncio.CancelledError:
                if step.key in self.cancelled:
                    continue
                self.cancel_branch(step.key)
                raise
            self.guard(current())
            if attempt.result is not None and step.key in attempt.subscribers:
                results[step.key] = attempt.result
        return {
            key: result for key, result in results.items() if key not in self.cancelled
        }
