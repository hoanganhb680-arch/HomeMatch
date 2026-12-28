"""Turn policy after receipt reconciliation. No session, provider or transport access."""

from dataclasses import dataclass

from .chat_research import interrupt_search, resolve_search_turn
from .domain import BUDGET_AMOUNTS, COST_SCOPE, contains_quote
from .elicitation import (
    SEARCH_QUESTION_DIRECTIVES,
    Envelope,
    advance,
    control,
    missing,
    recap,
    resolved_fields,
)
from .gemini_wire import GeminiReply, message_segments


@dataclass(frozen=True)
class Completion:
    state: dict
    text: str
    search_origin: str | None
    blocked_handoff: bool


def _current_envelope(provider_reply: GeminiReply, text: str, profile: dict) -> Envelope:
    segments = message_segments(text)
    reply = provider_reply.envelope(segments)
    directive = reply.user_directive
    asking_for_search = directive and directive.kind in SEARCH_QUESTION_DIRECTIVES
    resolved = resolved_fields(profile, include_defaults=not asking_for_search)
    if resolved.intersection(reply.question_fields):
        # A form edit can resolve even a first question during the model call.
        questions = [q for q in provider_reply.questions if q.field not in resolved]
        reply = provider_reply.model_copy(update={"questions": questions}).envelope(segments)
    return reply


def _bind_budget_question(pending, reply, provider_reply, profile, text):
    """Defer the basis of a shown question without reinterpreting an existing default."""
    pending.pop("budget_answer", None)
    field = pending.get("waiting_for")
    items = profile["profile"]["items"]
    if (
        not provider_reply
        or field not in BUDGET_AMOUNTS
        or field not in reply.question_fields
        or items.get(field, {}).get("scope") != "PERSISTENT"
        or any(
            items.get(k, {}).get("scope") == "CURRENT_SEARCH" for k in BUDGET_AMOUNTS | {COST_SCOPE}
        )
    ):
        return
    expenses = [q.expense for q in provider_reply.questions if q.field == field]
    if (
        len(expenses) == 1
        and (expense := expenses[0])
        and expense.basis != "UNSPECIFIED"
        and contains_quote(text, expense.component)
    ):
        pending["budget_answer"] = {"basis": expense.basis, "versions": profile["versions"]}


def _pause_invalid(state, text, reply, profile, run_id):
    state = interrupt_search(state)
    directive = reply.user_directive if reply is not None else None
    if directive and directive.kind in {"STOP_QUESTIONS", "SKIP_REMAINDER"}:
        try:
            state = control(state, text, directive)
        except ValueError:
            pass
    state = control(state, text)
    if state["mode"] == "ACTIVE":
        state.update(mode="PAUSED", stop_reason="ENVELOPE_INVALID")
    state.update(
        last_applied_turn_id=run_id,
        consecutive_question_turns=0,
        pending_questions=[],
        core_resolved=not missing(profile, state),
    )
    return state


def _verified_answer_at_commit(binding, receipts, profile):
    """An independent timing decision cannot authorise a stale snapshot."""
    field, value, before = binding
    if len(receipts) != 1:
        return False
    receipt = receipts[0]
    item = profile["profile"]["items"].get(field, {})
    after = dict(before)
    if receipt["status"] == "SUCCESS":
        after["current_search"] += 1
        if not any(
            change["field"] == field and change["scope"] == "CURRENT_SEARCH"
            for change in receipt["committed_changes"]
        ):
            return False
    elif receipt["status"] != "NO_CHANGE":
        return False
    return (
        receipt["versions"] == after == profile["versions"]
        and item.get("value") == value
        and item.get("scope") == "CURRENT_SEARCH"
    )


def complete_turn(
    *,
    state: dict,
    text: str,
    profile: dict,
    reply: GeminiReply | Envelope | None,
    receipts: list,
    counters: dict,
    unconfirmed_write: bool,
    run_id: str,
    answer_id: str,
) -> Completion:
    blocked_handoff = False
    search_origin = None
    phase = "provider_envelope"
    question_proposed = False
    unresolved_search = False
    provider_reply = None
    try:
        if isinstance(reply, GeminiReply):
            provider_reply, reply = reply, None
            question_proposed = bool(provider_reply.questions or provider_reply.rejected_questions)
            reply = _current_envelope(provider_reply, text, profile)
            unresolved_search = provider_reply.unresolved_search(reply)
            if binding := provider_reply._reviewed_answer:
                matches = _verified_answer_at_commit(binding, receipts, profile)
                counters["search_trace"]["version_match"] = matches
                unconfirmed_write = unconfirmed_write or not matches
        if reply is None:
            raise ValueError("missing or invalid structured reply")
        phase = "directive"
        if reply.question_control:
            if reply.user_directive is None or reply.user_directive.kind not in {
                "REQUEST_SEARCH",
                "CONTINUE_SEARCH",
                "DEFER_SEARCH",
                "HANDOFF",
            }:
                raise ValueError("a separate question control requires a search directive")
            # Apply question permissions before rendering the model's decision.
            state = control(state, text, reply.question_control)
        if unconfirmed_write:
            directive = reply.user_directive
            if directive and directive.kind in {
                "HANDOFF",
                "REQUEST_SEARCH",
                "CONTINUE_SEARCH",
            }:
                control(state, text, directive)  # Check grounding without applying the pause.
                blocked_handoff = True
                state = interrupt_search(state)
                directive = None
            reply = Envelope(
                reply_text="Có mục chưa cập nhật được trong hồ sơ.",
                user_directive=directive,
            )
        if unresolved_search:
            # Even a previously authorised search must not resume after ambiguous timing.
            state = interrupt_search(state)
            notice = "Mình chưa bắt đầu tìm vì chưa xác minh được yêu cầu. Bạn có thể gửi lại yêu cầu tìm."
            if unconfirmed_write:
                notice = f"{reply.reply_text} {notice}"
            reply = Envelope(reply_text=notice, user_directive=reply.user_directive)
        pending = state.get("pending_search")
        dispatch = None
        phase = "search_intent"
        if not unconfirmed_write or (
            reply.user_directive and reply.user_directive.kind == "DEFER_SEARCH"
        ):
            reply, pending, dispatch = resolve_search_turn(
                state, reply, profile, run_id, question_proposed=question_proposed
            )
            if (
                pending
                and reply.user_directive
                and reply.user_directive.kind in SEARCH_QUESTION_DIRECTIVES
            ):
                _bind_budget_question(pending, reply, provider_reply, profile, text)
        if "search_trace" in counters:
            counters["search_trace"] = dict(
                counters["search_trace"],
                directive=reply.user_directive.kind if reply.user_directive else None,
                pending_before=bool(state.get("pending_search")),
                pending_after=bool(pending),
                waiting_field=(state.get("pending_search") or {}).get("waiting_for"),
                proposed_fields=[q.field for q in provider_reply.questions]
                if provider_reply
                else [],
                written_fields=sorted(
                    {change["field"] for r in receipts for change in r["committed_changes"]}
                ),
                pending_active=bool(pending and not pending.get("interrupted")),
                transition=(
                    "DISPATCH"
                    if dispatch
                    else "INTERRUPTED"
                    if pending and pending.get("interrupted")
                    else "WAIT"
                    if pending
                    else "DEFER"
                    if reply.user_directive and reply.user_directive.kind == "DEFER_SEARCH"
                    else "IDLE"
                ),
                suppression=(
                    "REJECTED"
                    if provider_reply and provider_reply.rejected_questions
                    else "RESOLVED"
                    if question_proposed and not reply.questions
                    else None
                ),
                dispatch=bool(dispatch),
                shown=len(reply.questions),
            )
        phase = "write_claim"
        if reply.claims_profile_write:
            raise ValueError("only the runtime may report persistence")
        phase = "dialogue_policy"
        state = advance(state, text, profile, reply, run_id, answer_id)
        if pending:
            # Bind only a question that survived policy and will be shown.
            # This establishes which answer was requested, never its cost basis.
            if reply.user_directive and reply.user_directive.kind in SEARCH_QUESTION_DIRECTIVES:
                for question in state["pending_questions"]:
                    if question["field"] in BUDGET_AMOUNTS and question["field"] == pending.get(
                        "waiting_for"
                    ):
                        question["versions"] = dict(profile["versions"])
            state["pending_search"] = pending
        else:
            state.pop("pending_search", None)
        if dispatch:
            search_origin = dispatch
            state.update(mode="PAUSED", stop_reason="HANDOFF_REQUESTED", pending_questions=[])
        response_text = f"{recap(receipts)} {reply.reply_text}" if receipts else reply.reply_text
    except ValueError:
        counters.update(
            fallback=True,
            envelope_errors=counters["envelope_errors"] + 1,
            fallback_stage=counters.get("structured_error_stage", phase),
            fallback_committed_writes=sum(receipt["status"] == "SUCCESS" for receipt in receipts),
        )
        state = _pause_invalid(state, text, reply, profile, run_id)
        response_text = recap(receipts)
    return Completion(state, response_text, search_origin, blocked_handoff)
