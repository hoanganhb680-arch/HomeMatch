"""Reference model probes. These do not claim persistence or provider integration."""

import asyncio
import random
import time
from dataclasses import replace
from uuid import uuid4

import pytest
from prototype import server
from prototype.coordinator import (
    Finding,
    Harness,
    Refused,
    Scope,
    Step,
    fingerprint,
    ordered,
)

S = Scope(
    "tenant",
    "chat",
    "profile",
    (3, 7),
    1,
    frozenset({"read", "compare", "patch", "find"}),
    frozenset({"unit-a", "unit-b"}),
)
READ = Step("one", "read", "listing/7", ("unit-a",))
PATCH = Step("edit", "patch", "current", ("unit-b",), operation="mutation")
F = Finding(READ.resource, READ.targets, ("price",), True)


def harness(budget=6):
    return Harness(S, budget, time.monotonic() + 2)


@pytest.mark.parametrize(
    "scope",
    [
        replace(S, owner="other"),
        replace(S, epoch=2),
        replace(S, context="switched"),
        replace(S, snapshot="older"),
        replace(S, versions=(4, 7)),
        replace(S, versions=(3, 8)),
        replace(S, allowed=frozenset()),
        replace(S, targets=frozenset()),
    ],
)
def test_recheck_before_publication(scope):
    h = harness()
    a, _ = h.reserve(S, READ)
    with pytest.raises(Refused):
        h.settle(scope, READ, a.token, F)
    assert not h.evidence


@pytest.mark.parametrize(
    "bad",
    [
        replace(F, targets=("unit-b",)),
        replace(F, resource="listing/8"),
        replace(F, targets=()),
        replace(F, targets=("unit-a", "unit-b")),
    ],
)
def test_cross_unit_result_rejected(bad):
    h = harness()
    attempt, _ = h.reserve(S, READ)
    with pytest.raises(Refused, match="wrong_result"):
        h.settle(S, READ, attempt.token, bad)


def test_invalid_dependency_and_relabelled_cycle():
    with pytest.raises(Refused, match="invalid_dependency"):
        ordered([replace(READ, needs=("not-found",))])
    with pytest.raises(Refused, match="cycle"):
        ordered([replace(READ, needs=("edit",)), replace(PATCH, needs=("one",))])
    with pytest.raises(Refused, match="repeated_goal"):
        ordered(
            [
                READ,
                replace(PATCH, needs=("one",)),
                replace(READ, key="new-id", needs=("edit",)),
            ]
        )


def test_ambiguous_and_disallowed_actions_cannot_acquire_rights():
    h = harness()
    for step in (replace(READ, skill="book"), replace(READ, targets=("other",))):
        with pytest.raises(Refused, match="forbidden"):
            h.reserve(S, step)
    assert not h.attempts


def test_new_source_and_cursor_are_independent():
    h = harness()
    assert fingerprint({"a": 2, "b": 1}) == fingerprint({"b": 1, "a": 2})
    for resource in ["listing/7", "another/source", "empty-page", "page2"]:
        step = replace(READ, resource=resource)
        a, first = h.reserve(S, step)
        assert first
        h.settle(S, step, a.token, replace(F, resource=resource))
    assert len(h.evidence) == 4


def test_restart_boundary_is_not_a_retry():
    h = harness()
    a, _ = h.reserve(S, PATCH)
    h.abandon(a)
    with pytest.raises(Refused, match="reconcile"):
        h.reserve(S, replace(PATCH, key="new"))
    assert h.left == 4 and a.result is None


def test_stale_lease_and_duplicate_delivery():
    h = harness()
    a, _ = h.reserve(S, READ)
    with pytest.raises(Refused, match="lost_lease"):
        h.settle(S, READ, "expired", F)
    assert h.settle(S, READ, a.token, F)
    assert not h.settle(S, READ, a.token, F)
    assert len(h.events) == 2


def test_effect_restart_conflict_stop_and_fresh_intent():
    h = harness()
    a, _ = h.reserve(S, PATCH)
    result = Finding(
        "current", PATCH.targets, ("budget",), True, receipt=PATCH.operation
    )
    with pytest.raises(Refused, match="wrong_result"):
        h.settle(S, PATCH, a.token, replace(result, receipt=None))
    h.settle(S, PATCH, a.token, result)
    assert h.reserve(S, replace(PATCH, key="another-message")) == (a, False)
    with pytest.raises(Refused, match="conflict"):
        h.reserve(S, replace(PATCH, resource="persistent"))
    h.closed = True
    with pytest.raises(Refused):
        h.reserve(S, READ)
    assert a.result.receipt == PATCH.operation
    assert harness().reserve(S, READ)[1]


def test_no_unbounded_cache_or_question_replays():
    h = harness(3)
    h.ask(S, "fee")
    with pytest.raises(Refused, match="already_asked"):
        h.ask(S, "fee")
    h.reserve(S, READ)
    with pytest.raises(Refused, match="budget"):
        h.reserve(S, READ)
    expired = Harness(S, 3, 10, clock=lambda: 10)
    with pytest.raises(Refused, match="closed"):
        expired.reserve(S, READ)


@pytest.mark.asyncio
async def test_single_flight_cancelled_subscriber_and_out_of_order_dependency():
    h = harness()
    gate = asyncio.Event()
    calls = []

    async def read(step):
        calls.append(step)
        await gate.wait()
        return F

    a = asyncio.create_task(h.execute([READ], lambda: S, read))
    b = asyncio.create_task(h.execute([replace(READ, key="other")], lambda: S, read))
    await asyncio.sleep(0)
    h.cancel_branch("one")
    gate.set()
    assert await a == {}
    assert await b == {"other": F}
    assert calls == [READ]


@pytest.mark.asyncio
async def test_cancelling_the_leading_task_leaves_shared_read_alive():
    h = harness()
    gate = asyncio.Event()
    calls = []

    async def read(step):
        calls.append(step)
        await gate.wait()
        return F

    leader = asyncio.create_task(h.execute([READ], lambda: S, read))
    follower = asyncio.create_task(
        h.execute([replace(READ, key="peer")], lambda: S, read)
    )
    await asyncio.sleep(0)
    assert next(iter(h.attempts.values())).subscribers == {"one", "peer"}
    leader.cancel()
    with pytest.raises(asyncio.CancelledError):
        await leader
    gate.set()
    assert await follower == {"peer": F}
    assert calls == [READ]


@pytest.mark.asyncio
@pytest.mark.parametrize("step,terminal", [(READ, "cancelled"), (PATCH, "reconcile")])
async def test_last_subscriber_leaving_stops_work_and_preserves_uncertainty(
    step, terminal
):
    h = harness()
    started, stopped = asyncio.Event(), asyncio.Event()

    async def run(_):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    task = asyncio.create_task(h.execute([step], lambda: S, run))
    await asyncio.wait_for(started.wait(), 1)
    h.cancel_branch(step.key)
    assert await task == {}
    assert stopped.is_set()
    assert next(iter(h.attempts.values())).state == terminal
    with pytest.raises(Refused, match=terminal):
        h.reserve(S, replace(step, key="redelivery"))
    assert not h.evidence


@pytest.mark.asyncio
async def test_cancel_pending_step_before_dispatch_blocks_dependents():
    h = harness()
    calls = []

    async def read(step):
        calls.append(step)
        h.cancel_branch("later")
        return replace(F, resource=step.resource)

    later = replace(READ, key="later", resource="second", needs=("one",))
    child = replace(READ, key="child", resource="third", needs=("later",))
    result = await h.execute([child, later, READ], lambda: S, read)
    assert calls == [READ]
    assert result == {"one": F}


@pytest.mark.asyncio
async def test_incomplete_is_not_evidence_of_unavailability():
    h = harness()

    async def read(step):
        return replace(F, complete=False, facts=())

    result = await h.execute(
        [Step("new", "find", "city", needs=("one",)), READ], lambda: S, read
    )
    assert list(result) == ["one"] and not result["one"].complete
    assert ("blocked", "find") in h.events


@pytest.mark.asyncio
async def test_deadline_abandons_uncertain_write():
    h = Harness(S, 4, time.monotonic() + 0.08)

    async def never(step):
        await asyncio.Event().wait()

    with pytest.raises(TimeoutError):
        await h.execute([PATCH], lambda: S, never)
    assert next(iter(h.attempts.values())).state == "reconcile"


@pytest.mark.parametrize("seed", range(16))
def test_random_interleavings_preserve_at_most_once(seed):
    rng = random.Random(seed)
    h = harness(50)
    for i in range(70):
        step = replace(READ, key=str(i), resource=str(rng.randrange(5)))
        try:
            a, first = h.reserve(S, step)
            if first and rng.randrange(3):
                h.settle(S, step, a.token, replace(F, resource=step.resource))
            if rng.randrange(2):
                h.cancel_branch(step.key)
        except Refused as err:
            assert str(err) in {"cancelled", "budget"}
        assert len(h.attempts) == sum(kind == "dispatch" for kind, _ in h.events) <= 5
        assert 0 <= h.left <= 50


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action,targets,error",
    [
        ("find", ["invalid"], "unknown_target"),
        ("explain", [], "ambiguous_target"),
        ("compare", ["hue"], "ambiguous_target"),
        ("explain", ["lang"], "ambiguous_target"),
        ("defer", ["hue"], None),
    ],
)
async def test_untrusted_proposal(monkeypatch, action, targets, error):
    async def model(q):
        return server.Proposal(action=action, targets=targets, question="")

    monkeypatch.setattr(server, "propose", model)
    q = server.Query(
        request=uuid4(), text="arbitrary", surface="assistant", selected=["hue"]
    )
    if error:
        with pytest.raises(Refused, match=error):
            await server.review(q, "tenant")
    else:
        assert (await server.review(q, "tenant"))["events"] == []
