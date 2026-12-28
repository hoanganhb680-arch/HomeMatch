"""The model may request a search without providing usable evidence."""

import pytest

from app.gemini_wire import GeminiReply, message_segments


def test_price_recheck_cannot_borrow_a_component_from_a_separate_instruction():
    from types import SimpleNamespace

    from app.chat_model import _apply_budget_recheck, _budget_recheck_candidate
    from app.gemini_wire import BudgetRecheck, GeminiTurnPatch

    text = "Mỗi tháng tối đa 5 triệu. Tìm vài chỗ ở Ba Đình."
    turn = SimpleNamespace(message=SimpleNamespace(text=text), state={})
    patch = GeminiTurnPatch(
        criteria=[
            {
                "field": "budget.max",
                "op": "SET",
                "basis": "STATED",
                "value": 5000000,
                "evidence_text": "năm triệu",
            }
        ]
    )
    missing = dict(enumerate(patch.criteria))
    price = _budget_recheck_candidate(turn, patch, missing)
    check = BudgetRecheck(
        field="budget.max",
        amount=5000000,
        quote=text,
        basis="TOTAL_COST",
        subject="chỗ ở Ba Đình",
    )
    assert _apply_budget_recheck(turn, patch, missing, price, check) == (patch, False)


@pytest.mark.parametrize("inherited", [True, False])
def test_recovered_amount_preserves_explicit_basis_and_cannot_erase_default(inherited):
    from types import SimpleNamespace

    from app.chat_model import _apply_budget_recheck, _budget_recheck_candidate
    from app.gemini_wire import BudgetRecheck, GeminiTurnPatch

    clause = "Ngân sách 5 triệu." if inherited else "Tổng cả phí tối đa 5 triệu."
    items = {"budget.cost_scope": {"value": "RENT_ONLY"}} if inherited else {}
    turn = SimpleNamespace(
        message=SimpleNamespace(text=clause), state={}, profile={"profile": {"items": items}}
    )
    edits = [{"field": "budget.max", "value": 5000000, "evidence_text": "năm triệu"}]
    if inherited:
        edits.append(
            {"field": "budget.cost_scope", "value": "TOTAL_COST", "evidence_text": "bao gồm phí"}
        )
    patch = GeminiTurnPatch(criteria=[dict(c, op="SET", basis="STATED") for c in edits])
    missing = dict(enumerate(patch.criteria))
    price = _budget_recheck_candidate(turn, patch, missing)
    check = BudgetRecheck(
        field="budget.max",
        amount=5000000,
        quote=clause,
        basis="UNSPECIFIED" if inherited else "TOTAL_COST",
        subject=None if inherited else "Tổng cả phí",
    )
    updated, complete = _apply_budget_recheck(turn, patch, missing, price, check)
    assert complete is not inherited
    if inherited:
        assert updated == patch
    else:
        assert [(c.field, c.value) for c in updated.criteria] == [
            ("budget.max", 5000000),
            ("budget.cost_scope", "TOTAL_COST"),
        ]


@pytest.mark.parametrize(
    "quote,review", [("Show me listings now.", False), ("I need a lift.", True), ("invented", True)]
)
def test_explicit_final_delegation_covers_the_unresolved_ending(quote, review):
    reply = GeminiReply(
        reply_text="",
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote={"turn": "CURRENT", "instruction": quote},
        preference_patch=[
            {
                "op": "SET",
                "field": "amenities.elevator",
                "value": True,
                "basis": "STATED",
                "evidence_text": "I need a lift.",
            }
        ],
    )
    assert reply.needs_search_review("I need a lift. Show me listings now.") is review


@pytest.mark.parametrize("grant", [True, False])
async def test_deferred_profile_checks_scope_and_edits_in_one_review(grant):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    phrase = "Use for future searches" if grant else "Save for now"
    text = phrase + ": I need a lift. No listings yet."
    turn = SimpleNamespace(
        counters={},
        message=SimpleNamespace(text=text),
        profile={
            "profile": {"items": {}, "unresolved_notes": []},
            "versions": {"persistent": 0, "current_search": 0},
        },
    )
    calls = []

    class Reviewer(LiveAgent):
        def __init__(self):
            self.residual_catalog = ""

        async def structured_decision(self, current, schema, instruction, data):
            calls.append(schema.__name__)
            return schema.model_validate(
                {
                    "criteria": [
                        {
                            "op": "SET",
                            "field": "amenities.elevator",
                            "value": True,
                            "basis": "STATED",
                            "evidence_text": "I need a lift.",
                            "scope": "PERSISTENT",
                            "scope_evidence": phrase,
                        }
                    ],
                    "scopes": {
                        "decisions": [
                            {
                                "index": 0,
                                "scope": "PERSISTENT" if grant else "CURRENT_SEARCH",
                                "consent": phrase if grant else None,
                            }
                        ]
                    },
                }
            )

    patch = await Reviewer().resolve_profile(turn, [], check_scopes=True)
    assert len(calls) == 1
    assert patch.criteria[0].scope == ("PERSISTENT" if grant else "CURRENT_SEARCH")
    assert patch.criteria[0].scope_evidence == (phrase if grant else None)


@pytest.mark.parametrize("detail,expected", [("phòng thuê", False), ("thuê", False), ("trọ", True)])
def test_rental_context_cannot_double_as_category_evidence(detail, expected):
    text = "Tôi muốn thuê phòng trọ" if expected else "Mình tìm phòng thuê"
    decision = GeminiReply.model_validate(
        {
            "rental_context": {"noun": "phòng", "action": "thuê"},
            "housing_choices": [{"option": "ROOM", "detail": detail}],
            "preference_patch": [
                {
                    "field": "property_type",
                    "op": "SET",
                    "value": ["ROOM"],
                    "strength": "HARD",
                    "basis": "STATED",
                    "evidence_text": text,
                }
            ],
            "search_decision": "KEEP_SEARCH_STATE",
            "reply_text": "",
        }
    )
    assert bool(decision.proposed_changes().ground_housing(text).stated_batches()) is expected


@pytest.mark.parametrize(
    "extra,review",
    [("", False), (" Nếu tăng trần lên 6 triệu thì sao?", True), (" Có máy giặt.", True)],
)
def test_defer_requires_review_for_unaccounted_clauses(extra, review):
    change = "Đổi ý rồi, mình muốn thuê căn hộ thay vì ở ghép"
    pause = "Khoan tìm, để hôm khác"
    decision = GeminiReply(
        housing_choices=[{"option": "APARTMENT", "detail": "căn hộ"}],
        preference_patch=[
            {
                "field": "property_type",
                "op": "SET",
                "value": ["APARTMENT"],
                "evidence_text": change,
                "basis": "STATED",
            }
        ],
        search_decision="POSTPONE",
        listing_request_quote={"turn": "CURRENT", "instruction": pause},
        reply_text="",
    )
    assert decision.needs_edit_review(f"{change}.{extra} {pause}.") is review
    assert decision.needs_edit_review(f"Nếu {change}. {pause}.")


@pytest.mark.parametrize(
    "statement,needs_review",
    [
        ("Đổi ý rồi, lần này mình muốn thuê căn hộ thay vì ở ghép.", False),
        ("muốn thuê căn hộ thay vì ở ghép", True),
        ("Lần trước tôi thuê căn hộ.", True),
        ("", True),
    ],
)
def test_defer_reconciles_short_field_quote_only_with_full_adopted_statement(
    statement, needs_review
):
    first = "Đổi ý rồi, lần này mình muốn thuê căn hộ thay vì ở ghép."
    pause = "Khoan tìm, để hôm khác."
    decision = GeminiReply(
        housing_choices=[{"option": "APARTMENT", "detail": "căn hộ"}],
        preference_patch=[
            {
                "field": "property_type",
                "op": "SET",
                "value": ["APARTMENT"],
                "evidence_text": "muốn thuê căn hộ thay vì ở ghép",
                "basis": "STATED",
            }
        ],
        search_decision="POSTPONE",
        listing_request_quote={"turn": "CURRENT", "instruction": pause, "adopted_edit": statement},
        reply_text="",
    )
    assert decision.needs_edit_review(f"{first} {pause}") is needs_review
    assert decision.needs_edit_review(f"Nếu {first} {pause}")
    assert decision.needs_edit_review(f"{first} Cần ban công. {pause}")
    assert decision.needs_edit_review(f"{first} Đặt cọc rồi mới {pause}")


@pytest.mark.parametrize(
    "evidence,align",
    [
        ("mình cần nhà riêng", True),
        ("mình cần nhà Riêng", False),
        ("mình cần phòng riêng", False),
    ],
)
def test_align_edit_quote_requires_an_independent_exact_statement(evidence, align):
    first = "Mình cần nhà riêng."
    pause = "Dừng tìm nhé."
    reply = GeminiReply(
        preference_patch=[
            {
                "field": "property_type",
                "op": "SET",
                "value": ["HOUSE"],
                "evidence_text": evidence,
                "basis": "STATED",
            }
        ],
        search_decision="POSTPONE",
        listing_request_quote={"turn": "CURRENT", "instruction": pause, "adopted_edit": first},
        reply_text="",
    )
    text = f"{first} {pause}"
    aligned = reply.align_edit_quote(text)
    assert aligned.preference_patch.criteria[0].evidence_text == (first[:-1] if align else evidence)
    assert aligned.needs_edit_review(text) is not align
    assert reply.align_edit_quote(f"Nếu {text}") == reply
    assert reply.align_edit_quote(f"{first} Còn chỗ không? {pause}") == reply
    reply.listing_request_quote.adopted_edit = ""
    assert reply.align_edit_quote(text) == reply


@pytest.mark.parametrize(
    "span,scope,basis,expected",
    [
        ("tìm chỗ ở ghép tại Hà Đông", "CURRENT_SEARCH", "STATED", True),
        ("Hà Đông", "CURRENT_SEARCH", "STATED", False),
        ("tìm chỗ ở ghép tại Hà Đông", "PERSISTENT", "STATED", False),
        ("tìm chỗ ở ghép tại Hà Đông", "CURRENT_SEARCH", "EXPLORATORY", False),
    ],
)
def test_one_explicit_choice_inside_an_adopted_clause(span, scope, basis, expected):
    from app.gemini_wire import GeminiTurnPatch

    message = "Mình muốn tìm chỗ ở ghép tại Hà Đông."
    proposal = GeminiTurnPatch(
        housing_choices=[{"option": "SHARED_ROOM", "detail": "ở ghép"}],
        criteria=[
            {
                "field": "location.area",
                "op": "SET",
                "value": "Hà Đông",
                "scope": scope,
                "basis": basis,
                "evidence_text": span,
            }
        ],
    )
    checked = proposal.complete_housing(message).ground_housing(message)
    types = [c for c in checked.criteria if c.field == "property_type"]
    assert bool(types) == expected
    if expected:
        assert types[0].value == ["SHARED_ROOM"]
        assert types[0].strength is None and types[0].scope == "CURRENT_SEARCH"
        assert checked.complete_housing(message).ground_housing(message) == checked


@pytest.mark.parametrize("competing", [True, False])
async def test_choice_recovery_checks_intent_before_filtering_and_counts_only_rejections(competing):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.gemini_wire import GeminiTurnPatch

    text = "Tìm chỗ ở ghép tại Hà Đông."
    items = [
        {
            "field": "location.area",
            "op": "SET",
            "value": "Hà Đông",
            "scope": "CURRENT_SEARCH",
            "basis": "STATED",
            "evidence_text": text,
        }
    ]
    if competing:
        items.append(
            {
                "field": "property_type",
                "op": "SET",
                "value": ["SHARED_ROOM"],
                "basis": "EXPLORATORY",
                "evidence_text": "ở ghép",
            }
        )
    proposal = GeminiTurnPatch(
        housing_choices=[{"option": "SHARED_ROOM", "detail": "ở ghép"}], criteria=items
    )
    turn = SimpleNamespace(
        message=SimpleNamespace(text=text), counters={}, unconfirmed_writes=set(), state={}
    )
    (batch,) = await LiveAgent.gemini_batches(None, turn, proposal)
    fields = {c["field"] for c in batch["operations"]}
    assert fields == ({"location.area"} if competing else {"location.area", "property_type"})
    assert not turn.unconfirmed_writes
    assert "rejected_housing_edits" not in turn.counters


@pytest.mark.parametrize(
    "clause,relation,accepted",
    [
        ("Tôi thường làm việc ở Thư viện A", None, False),
        ("Tôi thường làm việc ở Thư viện A", "Thư viện A", False),
        ("Tôi thường làm việc ở Thư viện A", "cần ở gần", False),
        ("Tôi muốn nhà gần Thư viện A", "muốn nhà gần", True),
        ("I want to live near Thư viện A", "live near", True),
    ],
)
async def test_anchor_needs_a_rental_relation_beyond_a_personal_place_name(
    clause, relation, accepted
):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.gemini_wire import GeminiTurnPatch

    entry = {
        "field": "location.anchor",
        "op": "SET",
        "value": "Thư viện A",
        "evidence_text": clause,
        "basis": "STATED",
    }
    if relation:
        entry["location_relation"] = relation
    turn = SimpleNamespace(
        message=SimpleNamespace(text=clause), counters={}, unconfirmed_writes=set(), state={}
    )
    batches = await LiveAgent.gemini_batches(None, turn, GeminiTurnPatch(criteria=[entry]))
    assert bool(batches) is accepted
    assert bool(turn.unconfirmed_writes) is not accepted
    if accepted:
        (operation,) = batches[0]["operations"]
        assert operation["value"] == "Thư viện A" and "location_relation" not in operation


@pytest.mark.parametrize("consent", ["Lưu cho các lần sau", "bằng chứng bịa", None])
async def test_missing_note_grant_requires_separate_verified_scope_decision(consent):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.gemini_wire import GeminiTurnPatch, ResolveScopedResiduals

    note = "chỉ lấy phòng tầng cao nếu có lối thoát thứ hai"
    message = f"Ở Hà Đông. Lưu cho các lần sau: {note}. Tìm ngay."
    patch = GeminiTurnPatch(
        criteria=[
            {
                "op": "SET",
                "field": "location.area",
                "value": "Hà Đông",
                "evidence_text": "Hà Đông",
                "basis": "STATED",
            },
            {
                "field": "CONDITIONAL_RELATION",
                "scope": "PERSISTENT",
                "evidence_text": note,
                "basis": "STATED",
            },
        ]
    )
    turn = SimpleNamespace(
        message=SimpleNamespace(text=message), counters={}, state={}, unconfirmed_writes=set()
    )
    calls = []

    async def review(turn, schema, system, data):
        assert schema is ResolveScopedResiduals
        calls.append(data["scope_proposals"])
        return schema(
            decisions=[{"index": 1, "disposition": "KEEP"}],
            scopes={"decisions": [{"index": 1, "scope": "PERSISTENT", "consent": consent}]},
        )

    agent = object.__new__(LiveAgent)
    agent.residual_catalog = ""
    agent.structured_decision = review
    checked, complete = await agent.recover_edit_evidence(turn, patch, [])
    batches = await agent.gemini_batches(turn, checked)
    assert calls == [
        [
            {
                "index": 1,
                "field": "CONDITIONAL_RELATION",
                "excerpt": note,
                "source_sentence": f"Lưu cho các lần sau: {note}.",
            }
        ]
    ]
    if consent and consent in message:
        assert complete and not turn.unconfirmed_writes
        assert [b["scope"] for b in batches] == ["CURRENT_SEARCH", "PERSISTENT"]
        assert batches[1]["unresolved_notes"][0]["scope_evidence"] == consent
    else:
        assert turn.unconfirmed_writes and not batches


def test_no_search_reference_cannot_authorize_action_or_invalidate_independent_edit():
    data = {
        "reply_text": "",
        "search_decision": "KEEP_SEARCH_STATE",
        "listing_request_quote": {
            "turn": "NONE",
            "instruction": "Wait.",
            "adopted_edit": "In York.",
        },
        "preference_patch": [
            {
                "op": "SET",
                "field": "location.area",
                "value": "York",
                "basis": "STATED",
                "evidence_text": "In York.",
            }
        ],
    }
    reply = GeminiReply.model_validate(data)
    assert reply.listing_request_quote is None
    filtered = reply.filtered_reply("In York. Wait.")
    assert filtered.envelope(["In York.", "Wait."]).user_directive is None
    assert reply.proposed_changes().criteria[0].value == "York"
    with pytest.raises(ValueError):
        GeminiReply.model_validate(dict(data, search_decision="REQUEST_LISTINGS_NOW"))


@pytest.mark.parametrize("repeat_first,delay", [(True, 0), (False, 0), (False, 3)])
async def test_current_turn_reference_cannot_skip_a_separate_timing_clause(repeat_first, delay):
    import asyncio
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    first = "Tôi đang tìm phòng thuê ở Cầu Giấy."
    decision = GeminiReply(
        preference_patch=[
            {
                "field": "location.area",
                "op": "SET",
                "value": "Cầu Giấy",
                "evidence_text": first,
                "basis": "STATED",
            }
        ],
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote={"turn": "CURRENT"},
        reply_text="",
    )
    assert not decision.needs_search_review(first)
    assert decision.needs_search_review(first + " Chỉ lưu nhu cầu lần này thôi.")
    last = "Chỉ lưu nhu cầu lần này thôi." if repeat_first else "Xem các lựa chọn ngay."
    text = f"{first} {last}"
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 8,
        state={},
    )

    async def review(current, schema, instruction, data):
        if delay:
            await asyncio.sleep(delay)
        return schema(decision="REQUEST_LISTINGS_NOW", evidence=first if repeat_first else last)

    checked = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=review), turn, decision
    )
    assert checked.envelope(message_segments(text)).handoff_requested is not repeat_first


@pytest.mark.parametrize(
    "label,option,adopted",
    [
        ("ở ghép", "SHARED_ROOM", True),
        ("căn hộ", "APARTMENT", True),
        ("studio", "STUDIO", True),
        ("nhà nguyên căn", "HOUSE", True),
        ("phòng trọ", "ROOM", True),
        ("căn hộ", "HOUSE", False),
        ("phòng", "ROOM", False),
    ],
)
def test_catalog_choice_as_a_noun_still_requires_the_same_explicit_option(label, option, adopted):
    from app.gemini_wire import GeminiTurnPatch

    text = f"Lần này tôi muốn thuê {label}."
    patch = GeminiTurnPatch(
        rental_context={"noun": label, "action": "thuê"},
        housing_choices=[{"detail": label, "option": option}],
        criteria=[
            {
                "field": "property_type",
                "value": [option],
                "op": "SET",
                "basis": "STATED",
                "evidence_text": text,
            }
        ],
    )
    assert bool(patch.ground_housing(text).stated_batches()) is adopted


@pytest.mark.parametrize(
    "detail,option,accepted",
    [
        ("chỗ ở ghép", "SHARED_ROOM", True),
        ("chỗ ở ghép", "ROOM", False),
        ("chỗ ở ghép tại Hà Nội", "SHARED_ROOM", False),
    ],
)
def test_category_and_criterion_can_quote_different_extents(detail, option, accepted):
    from app.gemini_wire import GeminiTurnPatch

    text = "Mình muốn tìm chỗ ở ghép tại Hà Đông."
    patch = GeminiTurnPatch(
        rental_context={"noun": "chỗ ở ghép", "action": "tìm"},
        housing_choices=[{"detail": detail, "option": option}],
        criteria=[
            {
                "field": "property_type",
                "value": [option],
                "op": "SET",
                "basis": "STATED",
                "evidence_text": "ở ghép",
            }
        ],
    )
    assert bool(patch.ground_housing(text).stated_batches()) is accepted


@pytest.mark.parametrize(
    "choices,accepted",
    [
        ([], False),
        ([{"option": "HOUSE", "detail": "villa"}], False),
        ([{"option": "ROOM", "detail": "villa"}], False),
        ([{"option": "ROOM", "detail": "private bedsit"}], False),
        ([{"option": "ROOM", "detail": "bedsit"}], True),
    ],
)
def test_category_needs_its_own_evidence_in_the_adopted_clause(choices, accepted):
    from app.gemini_wire import GeminiTurnPatch

    message = "The old villa was expensive. I'd prefer a bedsit in Bristol."
    patch = GeminiTurnPatch(
        housing_choices=choices,
        criteria=[
            {
                "field": field,
                "value": value,
                "op": "SET",
                "basis": "STATED",
                "evidence_text": "I'd prefer a bedsit in Bristol.",
            }
            for field, value in [("property_type", ["ROOM"]), ("location.area", "Bristol")]
        ],
    )
    checked = patch.ground_housing(message)
    assert [c.field for c in checked.criteria] == (
        ["property_type", "location.area"] if accepted else ["location.area"]
    )
    assert len(patch.criteria) == 2


@pytest.mark.parametrize(
    "first,review,evidence,expected",
    [
        ("WAIT_FOR_CLARIFICATION", "REQUEST_LISTINGS_NOW", "Look for a flat", None),
        ("WAIT_FOR_CLARIFICATION", "WAIT_FOR_CLARIFICATION", "old text", None),
        ("WAIT_FOR_CLARIFICATION", "WAIT_FOR_CLARIFICATION", "wait for my date", "REQUEST_SEARCH"),
        ("REQUEST_LISTINGS_NOW", "POSTPONE", "wait for my date", "DEFER_SEARCH"),
        ("REQUEST_LISTINGS_NOW", "WAIT_FOR_CLARIFICATION", "wait for my date", "REQUEST_SEARCH"),
    ],
)
async def test_repair_respects_the_current_message_and_cannot_escalate(
    first, review, evidence, expected
):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "Look for a flat. Please wait for my date."
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 8,
        state={},
    )

    async def decision(current, schema, instruction, data):
        assert data["current_message"] == text
        return schema(decision=review, evidence=evidence)

    model = SimpleNamespace(structured_decision=decision)
    reply = GeminiReply(search_decision=first, reply_text="Ok")
    revised = await LiveAgent.reconcile_search(model, turn, reply)
    directive = revised.envelope(message_segments(text)).user_directive
    assert (directive.kind if directive else None) == expected
    assert turn.counters["search_trace"] == {"review": review}
    assert bool(turn.counters.get("search_review_failed")) == (expected is None)


@pytest.mark.parametrize(
    "exception",
    [
        None,
        "stale",
        "interrupted",
        "wrong_field",
        "other_quote",
        "new_question",
        "mixed",
        "compact_mixed",
        "stale_question",
        "unrelated_question",
        "hidden_question",
        "question",
    ],
)
@pytest.mark.parametrize("legacy_question", [True, False])
async def test_pending_amount_review_requires_matching_live_request(
    monkeypatch, exception, legacy_question
):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "5 triệu nhé"
    if exception == "mixed":
        text += ", nhưng khoan tìm"
    if exception == "compact_mixed":
        text += ",nhưng khoan tìm"
    if exception == "question":
        text += "?"
    versions = {"persistent": 1, "current_search": 2}
    pending = {
        "request_run_id": "original",
        "waiting_for": "budget.min" if exception == "wrong_field" else "budget.max",
        "interrupted": exception == "interrupted",
        "budget_answer": {"basis": "RENT_ONLY", "versions": versions},
    }
    state = {"pending_search": pending}
    if legacy_question:
        state["pending_questions"] = [{"field": pending["waiting_for"]}]
    if exception == "hidden_question":
        state["pending_questions"] = []
    if exception in ("stale_question", "unrelated_question"):
        if not legacy_question:
            pending.pop("budget_answer")
        state["pending_questions"] = [
            {
                "field": "budget.max" if exception == "stale_question" else "budget.min",
                "versions": {**versions, "current_search": 1}
                if exception == "stale_question"
                else versions,
            }
        ]
    monkeypatch.setattr("app.chat_model.pending_search_context", lambda *_: state)
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 8,
        state=state,
        profile={
            "versions": {**versions, "current_search": 3} if exception == "stale" else versions
        },
    )
    reply = GeminiReply(
        search_decision="REQUEST_LISTINGS_NOW",
        reply_text="",
        questions=[{"kind": "CORE", "field": "budget.max", "text": "Bao nhiêu?"}]
        if exception == "new_question"
        else [],
        preference_patch=[
            {
                "field": "budget.max",
                "op": "SET",
                "value": 5000000,
                "basis": "STATED",
                "evidence_text": "5 triệu",
            }
        ],
    )

    async def review(current, schema, instruction, data):
        return schema(
            decision="CONTINUE", evidence="6 triệu" if exception == "other_quote" else text
        )

    checked = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=review), turn, reply
    )
    directive = checked.envelope(message_segments(text)).user_directive
    if exception:
        assert directive is None
    else:
        assert directive.kind == "CONTINUE_SEARCH"


@pytest.mark.parametrize(
    "decision,quote,review",
    [
        ("WAIT_FOR_CLARIFICATION", None, True),
        ("REQUEST_LISTINGS_NOW", "Find options.", True),
        ("REQUEST_LISTINGS_NOW", "Find options. Use my profile.", False),
        ("KEEP_SEARCH_STATE", None, False),
    ],
)
def test_only_review_ambiguous_transitions(decision, quote, review):
    reply = GeminiReply(search_decision=decision, listing_request_quote=quote, reply_text="Ok")
    assert reply.needs_search_review("Find options. Use my profile.") is review


@pytest.mark.parametrize(
    "quote,reason",
    [
        (None, "MISSING"),
        ("outside this conversation", "UNBOUND"),
        ("Find listings.", "GROUNDED"),
    ],
)
def test_decision_trace_identifies_loss_without_recording_quotes(quote, reason):
    reply = GeminiReply(
        search_decision="WAIT_FOR_CLARIFICATION", listing_request_quote=quote, reply_text="ok"
    )
    trace = reply.search_trace(message_segments("Find listings. Wait until I answer."))
    assert trace == {"decision": "WAIT_FOR_CLARIFICATION", "evidence": reason, "questions": 0}


@pytest.mark.parametrize(
    "decision,kind",
    [
        ("WAIT_FOR_CLARIFICATION", "REQUEST_SEARCH"),
        ("REQUEST_LISTINGS_NOW", "HANDOFF"),
        ("CONTINUE", "CONTINUE_SEARCH"),
        ("POSTPONE", "DEFER_SEARCH"),
    ],
)
def test_whole_turn_reference_is_bound_by_server(decision, kind):
    segments = message_segments("First clause. Another constraint.")
    reply = GeminiReply(
        search_decision=decision, listing_request_quote={"turn": "CURRENT"}, reply_text="Ok"
    )
    directive = reply.envelope(segments).user_directive
    assert directive.kind == kind and directive.evidence_text == " ".join(segments)
    with pytest.raises(ValueError):
        GeminiReply(
            search_decision=decision, listing_request_quote={"turn": "PREVIOUS"}, reply_text="Ok"
        )


@pytest.mark.parametrize(
    "basis,component,saved,expected",
    [
        ("RENT_ONLY", "base payment", {}, "RENT_ONLY"),
        ("TOTAL_COST", "including bills", {}, "TOTAL_COST"),
        ("UNSPECIFIED", None, {}, None),
        ("RENT_ONLY", "not in this message", {}, None),
        ("RENT_ONLY", "base payment", {"budget.max": {"state": "KNOWN", "value": 9}}, None),
    ],
)
def test_cost_subject_before_amount_needs_current_evidence_and_no_existing_amount(
    basis, component, saved, expected
):
    from app.gemini_wire import GeminiTurnPatch, SearchReview

    text = f"Wait for my {component if expected else 'limit'} before looking."
    patch = GeminiTurnPatch(criteria=[])
    review = SearchReview(
        evidence=text,
        decision="WAIT_FOR_CLARIFICATION",
        budget={"component": component, "basis": basis},
    )
    updated = review.pending_basis(patch, text, saved)
    if expected:
        (item,) = updated.criteria
        assert (item.scope, item.field, item.value, item.evidence_text) == (
            "CURRENT_SEARCH",
            "budget.cost_scope",
            expected,
            component,
        )
    else:
        assert updated == patch


@pytest.mark.parametrize("reference", [False, True])
async def test_review_positions_address_only_the_proposed_defaults(reference):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.gemini_wire import GeminiTurnPatch, SearchScopeReview

    visit = "This move I need a lift."
    later = "All future rentals must have parking."
    turn = SimpleNamespace(
        counters={},
        profile={"profile": {"items": {}}, "versions": {}},
        message=SimpleNamespace(text=visit + " " + later),
    )

    async def review(current, schema, instruction, data):
        if schema is GeminiTurnPatch:
            return schema.model_validate(
                {
                    "criteria": [
                        {
                            "field": "amenities.elevator",
                            "value": True,
                            "basis": "STATED",
                            "op": "SET",
                            "evidence_text": visit,
                        },
                        {
                            "field": "amenities.parking",
                            "value": True,
                            "basis": "STATED",
                            "op": "SET",
                            "evidence_text": later,
                            "scope": "PERSISTENT",
                            "scope_evidence": later,
                        },
                    ]
                }
            )
        assert schema is SearchScopeReview
        assert [(it["index"], it["field"]) for it in data["criteria"]] == [(0, "amenities.parking")]
        proof = {"consent_index": 0} if reference else {"consent": later}
        return schema(decisions=[{"index": 0, "scope": "PERSISTENT", **proof}])

    class ReviewAgent(LiveAgent):
        def __init__(self):
            self.structured_decision = review
            self.residual_catalog = ""

    patch = await ReviewAgent().resolve_profile(turn, [])
    assert [(c.field, c.scope) for c in patch.criteria] == [
        ("amenities.elevator", "CURRENT_SEARCH"),
        ("amenities.parking", "PERSISTENT"),
    ]
    assert patch.criteria[1].scope_evidence == later


def test_scope_reference_is_bound_to_its_proposal_and_current_message():
    from app.gemini_wire import (
        GeminiTurnPatch,
        ResolveScopedResiduals,
        ScopeAmountReview,
        SearchScopeReview,
        gemini_generation_schema,
    )

    for schema in (SearchScopeReview, ScopeAmountReview):
        wire = gemini_generation_schema(schema.model_json_schema())["$defs"]["ScopeDecision"]
        assert "consent_index" in wire["required"] and "consent" not in wire["properties"]
    nested = gemini_generation_schema(ResolveScopedResiduals.model_json_schema())
    fields = nested["$defs"]["ScopeDecision"]["properties"]
    assert "consent" in fields and "consent_index" not in fields
    text = "Always need a lift."
    item = {
        "field": "amenities.elevator",
        "op": "SET",
        "basis": "STATED",
        "value": True,
        "scope": "PERSISTENT",
        "evidence_text": text,
        "scope_evidence": text,
    }
    patch = GeminiTurnPatch(criteria=[item])
    decision = {"index": 0, "scope": "PERSISTENT", "consent_index": 0}
    review = SearchScopeReview(decisions=[decision])
    assert review.apply(patch, text, {0}, candidates=True) == patch
    with pytest.raises(ValueError):
        review.apply(patch, text, {0})
    with pytest.raises(ValueError):
        review.apply(patch, "A different search.", {0}, candidates=True)
    for changes in ({"scope_evidence": None}, {"scope": "CURRENT_SEARCH"}):
        with pytest.raises(ValueError):
            review.apply(GeminiTurnPatch(criteria=[item | changes]), text, {0}, candidates=True)
    for changes in (
        {"consent_index": 1},
        {"consent_index": False},
        {"consent": text},
        {"scope": "CURRENT_SEARCH"},
        {"consent_index": None},
    ):
        with pytest.raises(ValueError):
            SearchScopeReview(decisions=[decision | changes]).apply(
                patch, text, {0}, candidates=True
            )


@pytest.mark.parametrize("approved", [False, True])
async def test_info_and_launch_need_independent_delegation_even_with_current_reference(approved):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    question = "Would a larger apartment cost more?"
    task = "Send me the offers." if approved else "Save a preference."
    text = f"{task} {question}"
    reply = GeminiReply(
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote={"turn": "CURRENT"},
        information_answer={"question_quote": question, "explanation": "It depends."},
        reply_text="",
    )
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 8,
        state={},
    )

    async def review(current, schema, instruction, data):
        return schema(
            decision="REQUEST_LISTINGS_NOW" if approved else "KEEP_SEARCH_STATE", evidence=task
        )

    result = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=review), turn, reply
    )
    assert result.envelope(message_segments(text)).handoff_requested is approved
    assert turn.counters["search_trace"]["review"] == result.search_decision


async def test_recover_wait_after_profile_reconciliation_within_last_decision():
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "Find listings after I give you the total including bills."
    reply = GeminiReply(
        search_decision="WAIT_FOR_CLARIFICATION",
        reply_text="",
        questions=[{"kind": "CLARIFY", "field": "budget.max", "text": "Which amount?"}],
    )
    turn = SimpleNamespace(
        counters={"model_decisions": 2, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 7,
        state={},
        profile={"profile": {"items": {}}},
    )

    async def review(current, schema, instruction, data):
        current.counters["model_decisions"] += 1
        return schema(
            decision="WAIT_FOR_CLARIFICATION",
            evidence=text,
            budget={"component": "including bills", "basis": "TOTAL_COST"},
        )

    model = SimpleNamespace(structured_decision=review)
    checked = await LiveAgent.reconcile_search(model, turn, reply)
    assert checked.envelope(message_segments(text)).user_directive.kind == "REQUEST_SEARCH"
    assert checked.preference_patch.criteria[0].value == "TOTAL_COST"
    assert turn.counters["model_decisions"] == 3
    rejected = await LiveAgent.reconcile_search(model, turn, reply)
    assert rejected.search_decision == "KEEP_SEARCH_STATE"
    assert turn.counters["model_decisions"] == 3


@pytest.mark.parametrize(
    "decision,launch", [("CONTINUE", True), ("WAIT_FOR_CLARIFICATION", False), ("POSTPONE", False)]
)
async def test_unrelated_followup_cannot_decide_when_a_pending_request_runs(
    monkeypatch, decision, launch
):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.chat_research import resolve_search_turn

    text = "I will cycle."
    state = {"pending_search": {"request_run_id": "original", "waiting_for": "commute.mode"}}
    pending = {
        **state["pending_search"],
        "request_text": "Find a place after asking my travel mode.",
    }
    monkeypatch.setattr(
        "app.chat_model.pending_search_context", lambda *_: {"pending_search": pending}
    )
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        state=state,
        message=SimpleNamespace(text=text),
        remaining=lambda: 7,
    )
    reply = GeminiReply(
        search_decision="CONTINUE",
        listing_request_quote={"turn": "CURRENT"},
        reply_text="",
        questions=[{"kind": "CORE", "field": "property_type", "text": "Apartment?"}],
    )

    async def review(current, schema, instruction, data):
        assert data["pending"] == pending and data["proposed_questions"] == ["Apartment?"]
        return schema(decision=decision, evidence=text)

    checked = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=review), turn, reply
    )
    envelope = checked.envelope(message_segments(text))
    _, after, origin = resolve_search_turn(state, envelope, {"profile": {"items": {}}}, "new")
    assert origin == ("original" if launch else None)
    assert bool(after) == (decision == "WAIT_FOR_CLARIFICATION")
    assert bool(envelope.questions) == (decision == "WAIT_FOR_CLARIFICATION")


@pytest.mark.parametrize("unconfirmed", [False, True])
def test_inconclusive_review_reports_no_start_and_disarms_an_older_wait(unconfirmed):
    from app.chat_completion import complete_turn
    from app.elicitation import fresh_state

    counters = {
        "search_trace": {"review": "UNAVAILABLE"},
        "search_review_failed": True,
        "envelope_errors": 0,
    }
    state = dict(fresh_state(), pending_search={"request_run_id": "old"})
    reply = GeminiReply(search_decision="KEEP_SEARCH_STATE", reply_text="All set.")
    reply = reply.without_search("Actually wait", unresolved=True)
    result = complete_turn(
        state=state,
        text="Actually wait",
        profile={"profile": {"items": {}}},
        reply=reply,
        receipts=[],
        counters=counters,
        unconfirmed_write=unconfirmed,
        run_id="next",
        answer_id="answer",
    )
    assert not result.search_origin and result.state["pending_search"]["interrupted"]
    assert "chưa bắt đầu tìm" in result.text.lower()
    assert not counters["search_trace"]["dispatch"] and "All set" not in result.text


@pytest.mark.parametrize("decision", ["POSTPONE", "CONTINUE", "REQUEST_LISTINGS_NOW"])
def test_out_of_turn_search_evidence_cannot_keep_an_earlier_wait_armed(decision):
    from app.chat_completion import complete_turn
    from app.elicitation import fresh_state

    state = dict(fresh_state(), pending_search={"request_run_id": "old"})
    current = "Another issue."
    proposal = GeminiReply(
        search_decision=decision, listing_request_quote="a different turn", reply_text=""
    )
    counters = {"search_trace": proposal.search_trace([current]), "envelope_errors": 0}
    result = complete_turn(
        state=state,
        text=current,
        profile={"profile": {"items": {}}},
        reply=proposal,
        receipts=[],
        counters=counters,
        unconfirmed_write=False,
        run_id="now",
        answer_id="answer",
    )
    assert not result.search_origin and result.state["pending_search"]["interrupted"]
    assert not state["pending_search"].get("interrupted")


def test_suppressed_followup_never_mutates_ledger_state_by_reference():
    from app.chat_research import resolve_search_turn

    pending = {"request_run_id": "first", "waiting_for": "budget.max"}
    before = dict(pending)
    proposal = GeminiReply(
        search_decision="CONTINUE", listing_request_quote="Updated", reply_text=""
    )
    _, after, origin = resolve_search_turn(
        {"pending_search": pending},
        proposal.envelope(["Updated"]),
        {},
        "second",
        question_proposed=True,
    )
    assert pending == before and after["interrupted"] and origin is None


@pytest.mark.parametrize("review", ["POSTPONE", "KEEP_SEARCH_STATE", "WAIT_FOR_CLARIFICATION"])
async def test_trial_with_a_correction_cannot_become_a_normal_or_delayed_search(review):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "Try that alternative. Actually, can I just compare it?"
    proposal = GeminiReply(
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote="Try that alternative.",
        try_alternative=1,
        reply_text="",
    )
    proposal.authorize_trial("source", [{}], text)
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        state={},
        message=SimpleNamespace(text=text),
        remaining=lambda: 6,
    )

    async def decide(current, schema, instruction, data):
        assert data["current_message"] == text
        return schema(decision=review, evidence="can I just compare it?")

    reply = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=decide), turn, proposal
    )
    assert not reply.requests_search
    assert not reply.envelope(message_segments(text)).handoff_requested


@pytest.mark.parametrize(
    "decision,expected",
    [
        ("WAIT_FOR_CLARIFICATION", "REQUEST_SEARCH"),
        ("POSTPONE", "DEFER_SEARCH"),
        ("REQUEST_LISTINGS_NOW", "DEFER_SEARCH"),
    ],
)
async def test_deferral_with_a_proposed_question_cannot_launch_or_silently_drop_wait(
    monkeypatch, decision, expected
):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "Nhờ tìm nhà. Hãy hỏi mình mức chi trước khi tìm."
    monkeypatch.setattr("app.chat_model.pending_search_context", lambda *_: {})
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 8,
        state={},
    )
    reply = GeminiReply(
        search_decision="POSTPONE",
        listing_request_quote={"turn": "CURRENT"},
        reply_text="",
        questions=[{"kind": "CORE", "field": "budget.max", "text": "Chi tối đa bao nhiêu?"}],
    )

    async def review(current, schema, instruction, data):
        return schema(decision=decision, evidence=text)

    checked = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=review), turn, reply
    )
    envelope = checked.envelope(message_segments(text))
    assert envelope.user_directive.kind == expected
    assert bool(envelope.questions) == (expected == "REQUEST_SEARCH")
    assert not envelope.handoff_requested


@pytest.mark.parametrize(
    "error", [None, "duplicate", "partial", "mixed", "undecided", "wrong_quote", "other_field"]
)
async def test_deferred_review_checks_all_clauses_before_using_candidate(error):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent
    from app.gemini_wire import GeminiTurnPatch

    parts = ["Mình muốn ít nhất 25 m².", "Nếu lên 7 triệu thì sao?", "Tạm hoãn tìm nhé."]
    turn = SimpleNamespace(
        message=SimpleNamespace(text=" ".join(parts)),
        counters={},
        profile={"profile": {"items": {}, "unresolved_notes": []}, "versions": {}},
    )
    patch = GeminiTurnPatch(
        criteria=[
            {
                "field": "floor_area.min",
                "value": 25,
                "op": "SET",
                "basis": "STATED",
                "evidence_text": parts[0],
            }
        ]
    )
    calls = []

    async def decide(current, schema, system, data):
        calls.append(schema.__name__)
        if schema is GeminiTurnPatch:
            return GeminiTurnPatch(criteria=[])
        assert data["segments"] == parts
        assert "history" not in data
        rows = [
            {"index": i, "role": role}
            for i, role in enumerate(["ADOPTED", "HYPOTHETICAL", "POSTPONE"])
        ]
        if error == "duplicate":
            rows.append(rows[0])
        if error == "partial":
            rows.pop()
        if error == "mixed":
            rows[1]["role"] = "ADOPTED"
        if error == "undecided":
            rows[1]["role"] = "UNSURE"
        return schema(
            clauses=rows,
            field="budget.max" if error == "other_field" else "floor_area.min",
            quote="outside" if error == "wrong_quote" else parts[0],
            value=25,
            scope="CURRENT_SEARCH",
        )

    agent = object.__new__(LiveAgent)
    agent.structured_decision = decide
    agent.residual_catalog = "catalog"
    result = await agent.resolve_profile(turn, [], deferred_patch=patch)
    assert calls == ["DeferredEditReview"] + (["GeminiTurnPatch"] if error else [])
    assert result.criteria == ([] if error else patch.criteria)


@pytest.mark.parametrize(
    "scenario,expected",
    [
        ("SUCCESS", True),
        ("NO_CHANGE", True),
        ("CONFLICT", False),
        ("other_field", False),
        ("inherited", False),
        ("missing", False),
        ("stale_default", False),
        ("stale_search", False),
        ("different_amount", False),
        ("different_receipt", False),
    ],
)
def test_pending_answer_requires_exact_committed_snapshot(scenario, expected):
    from app.chat_completion import _verified_answer_at_commit

    before = {"persistent": 1, "current_search": 2}
    after = {**before, "current_search": 2 if scenario == "NO_CHANGE" else 3}
    change = {
        "field": "budget.min" if scenario == "other_field" else "budget.max",
        "scope": "CURRENT_SEARCH",
    }
    receipt = {
        "status": scenario if scenario in {"NO_CHANGE", "CONFLICT"} else "SUCCESS",
        "versions": before if scenario == "different_receipt" else after,
        "committed_changes": [] if scenario == "NO_CHANGE" else [change],
    }
    item = {
        "value": 4000000 if scenario == "different_amount" else 5000000,
        "scope": "PERSISTENT" if scenario == "inherited" else "CURRENT_SEARCH",
    }
    versions = dict(after)
    if scenario == "stale_default":
        versions["persistent"] += 1
    if scenario == "stale_search":
        versions["current_search"] += 1
    profile = {"versions": versions, "profile": {"items": {"budget.max": item}}}
    receipts = [] if scenario == "missing" else [receipt]
    assert (
        _verified_answer_at_commit(("budget.max", 5000000, before), receipts, profile) is expected
    )


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        "partial",
        "duplicate",
        "condition",
        "mutated",
        "mixed",
        "missing_grant",
        "question",
        "other_grant",
    ],
)
def test_only_unique_complete_sentence_can_repair_initial_case(invalid):
    from app.gemini_wire import GeminiTurnPatch

    source = "Luôn lưu mặc định là phải có ban công"
    excerpt = source[0].lower() + source[1:]
    msg = source + "."
    consent = excerpt
    if invalid == "partial":
        msg = source + " nếu ở một mình."
    if invalid == "duplicate":
        msg += " " + source + "."
    if invalid == "condition":
        msg = "Nếu " + source + "."
    if invalid == "mutated":
        excerpt = excerpt.replace("phải", "nên")
    if invalid == "mixed":
        msg = source + ", nếu phù hợp."
    if invalid == "missing_grant":
        consent = None
    if invalid == "question":
        msg = source + "?"
    if invalid == "other_grant":
        consent = "Đặt tiêu chí khác làm mặc định."
        msg += " " + consent
    patch = GeminiTurnPatch(
        criteria=[
            {
                "op": "SET",
                "field": "amenities.balcony",
                "value": True,
                "basis": "STATED",
                "scope": "PERSISTENT",
                "evidence_text": excerpt,
                "scope_evidence": consent,
            }
        ]
    )
    aligned = patch.align_source_sentences(msg)
    if invalid:
        assert aligned == patch
    else:
        assert aligned.criteria[0].evidence_text == aligned.criteria[0].scope_evidence == source
    assert patch.criteria[0].evidence_text == excerpt


@pytest.mark.parametrize("scoped", [False, True])
def test_mapped_operation_requires_the_same_explicit_strength_as_direct_edit(scoped):
    from app.gemini_wire import ResolveResiduals, ResolveScopedResiduals, gemini_generation_schema

    schema = ResolveScopedResiduals if scoped else ResolveResiduals
    mapped = gemini_generation_schema(schema.model_json_schema())["$defs"]["Operation"]
    direct = gemini_generation_schema(GeminiReply.model_json_schema())["$defs"][
        "GeminiCatalogCriterion"
    ]
    assert {"strength", "value"} <= set(mapped["required"])
    assert mapped["properties"]["strength"] == direct["properties"]["strength"]
    assert {"type": "null"} in mapped["properties"]["strength"]["anyOf"]
    assert "scope" not in mapped["required"] and "evidence_text" not in mapped["required"]


@pytest.mark.parametrize(
    "middle,review",
    [
        ("", False),
        ("Tôi chỉ nhận nhà nếu có biên bản. ", True),
        ("I need space to park a bicycle. ", True),
    ],
)
def test_handoff_checks_unrepresented_sentences_before_search(middle, review):
    instruction = "Cho tôi xem phòng ngay."
    first = "Nhà phải có thang máy."
    text = first + " " + middle + instruction
    reply = GeminiReply(
        reply_text="",
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote={"turn": "CURRENT", "instruction": instruction},
        preference_patch=[
            {
                "field": "amenities.elevator",
                "value": True,
                "basis": "STATED",
                "op": "SET",
                "evidence_text": first,
            }
        ],
    )
    assert reply.needs_edit_review(text) is review
    if middle:
        old = reply.preference_patch.criteria[0]
        reply.preference_patch.criteria.append(
            old.model_copy(update={"evidence_text": middle.strip()})
        )
        assert not reply.needs_edit_review(text)


@pytest.mark.parametrize("disposition", ["KEEP", "UNCERTAIN"])
async def test_mixed_launch_and_note_share_review_without_losing_the_condition(
    monkeypatch, disposition
):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    edit = "I require a lift."
    condition = "For future searches I can move in early only if the inventory is signed."
    instruction = "Find rooms now."
    text = f"{edit} {condition} {instruction}"
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        remaining=lambda: 8,
        state={},
    )
    monkeypatch.setattr("app.chat_model.pending_search_context", lambda *_: {})
    proposal = GeminiReply(
        reply_text="",
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote={"turn": "CURRENT", "instruction": instruction},
        information_answer={"question_quote": text, "explanation": "Understood."},
        preference_patch=[
            {
                "field": "amenities.elevator",
                "op": "SET",
                "basis": "STATED",
                "value": True,
                "evidence_text": edit,
            },
            {
                "field": "CONDITIONAL_RELATION",
                "scope": "PERSISTENT",
                "basis": "STATED",
                "evidence_text": condition,
                "scope_evidence": "For future searches",
            },
        ],
    )
    calls = []

    class Reviewer(LiveAgent):
        def __init__(self):
            self.residual_catalog = ""

        async def structured_decision(self, current, schema, system, data):
            calls.append(schema.__name__)
            assert data["proposals"] == [{"index": 1, "quote": condition}]
            return schema.model_validate(
                {
                    "decision": "REQUEST_LISTINGS_NOW",
                    "evidence": instruction,
                    "residuals": {"decisions": [{"index": 1, "disposition": disposition}]},
                }
            )

    agent = Reviewer()
    checked = await agent.reconcile_search(turn, proposal)
    assert checked.envelope(message_segments(text)).handoff_requested
    patch = checked.preference_patch
    review = agent.resolve_residuals(turn, patch, [(1, patch.criteria[1])], [])
    if disposition == "UNCERTAIN":
        with pytest.raises(ValueError, match="Residual meaning uncertain"):
            await review
    else:
        result = await review
        assert result.criteria[1].scope == "PERSISTENT"
        assert result.criteria[1].evidence_text == condition
    assert calls == ["SearchResidualReview"]


@pytest.mark.parametrize("conditional", [True, False])
async def test_fresh_search_review_separates_proposed_question_from_user_condition(conditional):
    from types import SimpleNamespace

    from app.chat_model import LiveAgent

    text = "Cho mình xem các tin phù hợp" + (
        " sau khi mình chốt loại nhà." if conditional else " luôn nhé."
    )
    reply = GeminiReply(
        search_decision="REQUEST_LISTINGS_NOW",
        listing_request_quote={"turn": "CURRENT"},
        reply_text="",
        questions=[
            {"kind": "CORE", "field": "property_type", "text": "Bạn muốn thuê loại nhà nào?"}
        ],
    )
    turn = SimpleNamespace(
        counters={"model_decisions": 1, "search_trace": {}},
        message=SimpleNamespace(text=text),
        state={},
        remaining=lambda: 8,
    )

    async def review(current, schema, instruction, data):
        assert data["current_message"] == text
        assert "proposed_questions" not in data
        return schema(
            decision="WAIT_FOR_CLARIFICATION" if conditional else "REQUEST_LISTINGS_NOW",
            evidence=text,
        )

    checked = await LiveAgent.reconcile_search(
        SimpleNamespace(structured_decision=review), turn, reply
    )
    envelope = checked.envelope(message_segments(text))
    assert envelope.handoff_requested is not conditional
    assert bool(envelope.questions) is conditional
