"""Thread question policy, shared with the live agent, and an offline scripted fixture."""

from copy import deepcopy
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .domain import FIELD_POLICIES, contains_quote
from .grounding_v2 import select_high_infogain_fields

CORE = (("location.area", "location.anchor"), ("budget.target", "budget.max"), ("property_type",))
SEARCH_QUESTION_DIRECTIVES = {"REQUEST_SEARCH", "CONTINUE_SEARCH"}
DIRECTIVE_REASON = {
    "STOP_QUESTIONS": "USER_REQUESTED_STOP",
    "SKIP_REMAINDER": "USER_SKIPPED_REMAINING",
    "HANDOFF": "HANDOFF_REQUESTED",
}
STICKY = {
    "USER_REQUESTED_STOP",
    "HANDOFF_REQUESTED",
    "QUESTION_BUDGET_EXHAUSTED",
    "USER_SKIPPED_REMAINING",
}
StopReason = Literal[
    "USER_REQUESTED_STOP",
    "HANDOFF_REQUESTED",
    "QUESTION_BUDGET_EXHAUSTED",
    "USER_SKIPPED_REMAINING",
    "TOPIC_CHANGED",
    "CORE_SUFFICIENT",
    "NO_RELEVANT_FIELDS",
]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Question(Model):
    kind: Literal["CLARIFY", "CORE", "CONTEXTUAL", "DISCOVERY"]
    field: str | None = None
    proposed_value: str | None = None


class Update(Model):
    action: Literal["UNCHANGED", "CONTINUE", "SUFFICIENT", "PAUSE", "STOP"] = "UNCHANGED"
    skipped_fields: list[str] = Field(default_factory=list, max_length=10)
    deferred_fields: list[str] = Field(default_factory=list, max_length=10)
    stop_reason: StopReason | None = None


class UserDirective(Model):
    kind: Literal[
        "STOP_QUESTIONS",
        "RESUME_QUESTIONS",
        "SKIP_REMAINDER",
        "HANDOFF",
        "REQUEST_SEARCH",
        "CONTINUE_SEARCH",
        "DEFER_SEARCH",
    ]
    evidence_text: str = Field(min_length=1, max_length=4000)


class QuestionDirective(UserDirective):
    kind: Literal["STOP_QUESTIONS", "RESUME_QUESTIONS", "SKIP_REMAINDER"]


class Envelope(Model):
    reply_text: str = Field(min_length=1, max_length=1200)
    dialogue_actions: list[
        Literal[
            "INFORM",
            "REVISE",
            "REMOVE",
            "CONFIRM",
            "REQUEST_INFO",
            "HYPOTHETICAL",
            "CONTEXT_SIGNAL",
            "SKIP",
            "STOP",
            "OTHER",
            "TOPIC_CHANGE",
            "CLARIFY",
        ]
    ] = Field(default_factory=list, max_length=5)
    question_fields: list[str] = Field(default_factory=list, max_length=2)
    questions: list[Question] = Field(default_factory=list, max_length=2)
    elicitation_update: Update = Field(default_factory=Update)
    handoff_requested: bool = False
    user_directive: UserDirective | None = None
    question_control: QuestionDirective | None = Field(
        default=None,
        description="Independent question policy instruction accompanying a search directive.",
    )
    claims_profile_write: bool = False


def fresh_state():
    return {
        "mode": "ACTIVE",
        "episode_id": str(uuid4()),
        "pending_questions": [],
        "asked_fields": [],
        "skipped_fields": [],
        "deferred_fields": [],
        "consecutive_question_turns": 0,
        "open_discovery_asked": False,
        "stop_reason": None,
        "last_applied_turn_id": None,
    }


def begin_turn_state(state):
    """A malformed reply suppresses questions for that turn only."""
    if not state:
        return fresh_state()
    if state.get("mode") == "PAUSED" and state.get("stop_reason") == "ENVELOPE_INVALID":
        return {**state, "mode": "ACTIVE", "stop_reason": None}
    return state


def resolved_fields(profile, *, include_defaults=True):
    items = profile["profile"]["items"]
    return {
        k
        for k, v in items.items()
        if v["state"] in ("KNOWN", "INDIFFERENT")
        and (include_defaults or v.get("scope") != "PERSISTENT")
    }


def missing(profile, state):
    handled = (
        resolved_fields(profile) | set(state["skipped_fields"]) | set(state["deferred_fields"])
    )
    return [group[0] for group in CORE if not handled.intersection(group)]


def eligible(profile, state, *, include_defaults=True):
    if state["mode"] == "PAUSED" or state["consecutive_question_turns"] >= 3:
        return set()
    excluded = set(state["skipped_fields"] + state["deferred_fields"]) | resolved_fields(
        profile, include_defaults=include_defaults
    )
    return {k for k, p in FIELD_POLICIES.items() if p.priority != "LEARNED" and k not in excluded}


def rank_eligible_by_infogain(
    candidate_fields: list[str] | set[str],
    inventory_rows: list[dict],
) -> list[str]:
    """Order eligible fields by Shannon Entropy over active F05 inventory, skipping near-constant ones."""
    scored = select_high_infogain_fields(list(candidate_fields), inventory_rows)
    return [row["field"] for row in scored if not row["low_infogain_skip"]]


def current_dialogue_state(profile, state):
    pending = state.get("pending_search")
    resolved = resolved_fields(
        profile, include_defaults=not (pending and not pending.get("interrupted"))
    )
    return {
        **state,
        "core_resolved": not missing(profile, state),
        "pending_questions": [q for q in state["pending_questions"] if q["field"] not in resolved],
    }


def control(state, content, directive=None):
    state = deepcopy(state)
    if directive and not contains_quote(content, directive.evidence_text):
        raise ValueError("user directive needs a quote from the current message")
    kind = directive.kind if directive else None
    reason = DIRECTIVE_REASON.get(kind)
    if kind == "RESUME_QUESTIONS" and (
        state["mode"] != "ACTIVE" or state["consecutive_question_turns"] >= 3
    ):
        state.update(
            mode="ACTIVE",
            stop_reason=None,
            consecutive_question_turns=0,
            episode_id=str(uuid4()),
            open_discovery_asked=False,
            pending_questions=[],
        )
    elif not reason and state["consecutive_question_turns"] >= 3:
        reason = "QUESTION_BUDGET_EXHAUSTED"
    if reason:
        state.update(mode="PAUSED", stop_reason=reason, pending_questions=[])
    return state


def advance(previous, text, profile, reply, turn_id, message_id):
    if previous["last_applied_turn_id"] == turn_id:
        return previous
    state = control(previous, text, reply.user_directive)
    update = reply.elicitation_update
    kind = reply.user_directive.kind if reply.user_directive else None
    if reply.handoff_requested != (kind == "HANDOFF"):
        raise ValueError("handoff requires a matching user directive")
    if (
        update.stop_reason in DIRECTIVE_REASON.values()
        and DIRECTIVE_REASON.get(kind) != update.stop_reason
    ):
        raise ValueError("user stop reason requires a matching user directive")
    if (
        update.stop_reason == "QUESTION_BUDGET_EXHAUSTED"
        and state["stop_reason"] != update.stop_reason
    ):
        raise ValueError("question budget is calculated by the server")
    for key in ("deferred_fields", "skipped_fields"):
        values = getattr(update, key)
        if set(values) - FIELD_POLICIES.keys():
            raise ValueError("unknown field")
        state[key] = list(dict.fromkeys(state[key] + values))
    explicit_stop = state["stop_reason"] in STICKY
    if not explicit_stop and update.action in ("STOP", "PAUSE", "SUFFICIENT"):
        reason = update.stop_reason
        sufficient = update.action == "SUFFICIENT"
        if not reason or sufficient != (reason in ("NO_RELEVANT_FIELDS", "CORE_SUFFICIENT")):
            raise ValueError("inconsistent stop reason")
        if reason == "CORE_SUFFICIENT" and missing(profile, state):
            raise ValueError("core criteria remain")
        state.update(mode="SUFFICIENT" if sufficient else "PAUSED", stop_reason=reason)
    elif not explicit_stop and update.action == "CONTINUE":
        state.update(mode="ACTIVE", stop_reason=None)
    elif update.stop_reason is not None and not explicit_stop:
        raise ValueError("unexpected stop reason")
    fields = [q.field for q in reply.questions if q.field]
    if reply.question_fields != fields or len(set(fields)) != len(fields):
        raise ValueError("question metadata mismatch")
    if reply.reply_text.count("?") != len(reply.questions):
        raise ValueError("question count mismatch")
    if reply.questions and (state["mode"] != "ACTIVE" or state["consecutive_question_turns"] >= 3):
        raise ValueError("question budget exhausted")
    allowed = eligible(profile, state, include_defaults=kind not in SEARCH_QUESTION_DIRECTIVES)
    pending = []
    for q in reply.questions:
        if q.kind == "DISCOVERY":
            if (
                q.field is not None
                or state["open_discovery_asked"]
                or (kind not in {"REQUEST_SEARCH", "CONTINUE_SEARCH"} and missing(profile, state))
            ):
                raise ValueError("discovery unavailable")
            state["open_discovery_asked"] = True
        elif not q.field or q.field not in allowed:
            raise ValueError("ineligible question")
        pending.append(
            dict(
                q.model_dump(),
                question_id=str(uuid4()),
                message_id=message_id,
                episode_id=state["episode_id"],
                scope="CURRENT_SEARCH",
            )
        )
    state["pending_questions"] = pending
    state["asked_fields"] = list(dict.fromkeys(state["asked_fields"] + fields))
    state["consecutive_question_turns"] = state["consecutive_question_turns"] + 1 if pending else 0
    state["core_resolved"] = not missing(profile, state)
    state["last_applied_turn_id"] = turn_id
    return state


def recap(receipts):
    fields = dict.fromkeys(
        change["field"] for receipt in receipts for change in receipt["committed_changes"]
    )
    changed = [FIELD_POLICIES[field].label for field in fields if field in FIELD_POLICIES]
    if "unresolved_notes" in fields:
        changed.append("ghi chú về điều kiện thuê")
    if changed:
        return "Đã lưu " + ", ".join(changed).lower() + "."
    if receipts:
        return "Hồ sơ đã có thông tin này."
    return "Bạn có thể bổ sung nhu cầu thuê nhà bất cứ lúc nào."
