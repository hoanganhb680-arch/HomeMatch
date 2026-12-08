import pytest

from app.elicitation import Envelope, Question, advance, fresh_state
from app.fixture_agent import fixture_patch, fixture_reply

PROFILE = {
    "profile": {"items": {}, "unresolved_notes": []},
    "versions": {"current_search": 0, "persistent": 0},
}


@pytest.mark.parametrize(
    "utterance",
    [
        "Bạn tôi thuê 4 triệu",
        "Tôi từng thuê studio 3 triệu",
        "Nếu lên 4 triệu thì sao?",
        "Giá phòng 3 triệu có đắt không?",
        "Tôi thường làm việc ở nhà",
        "Tôi có mèo",
    ],
)
def test_no_inference_from_information_or_context(utterance):
    assert fixture_patch(utterance, PROFILE, fresh_state()) is None


def test_question_validation_rejects_unknown_and_unreported_questions():
    for reply in [
        Envelope(reply_text="Bạn muốn gì?"),
        Envelope(
            reply_text="Bạn muốn gì?",
            questions=[Question(kind="CLARIFY", field="bad")],
            question_fields=["bad"],
        ),
    ]:
        with pytest.raises(ValueError):
            advance(fresh_state(), "Chào", PROFILE, reply, "turn", "answer")


def test_pending_cat_signal_references_and_stop():
    state = fresh_state()
    answer = fixture_reply("Tôi có mèo", PROFILE, state)
    state = advance(state, "Tôi có mèo", PROFILE, answer, "turn", "answer")
    assert state["pending_questions"][0]["field"] == "living_rules.pets"
    patch = fixture_patch("Có", PROFILE, state)
    assert patch["operations"][0]["strength"] is None
    state["pending_questions"].append(dict(state["pending_questions"][0], field="property_type"))
    assert fixture_patch("Có", PROFILE, state) is None


def test_unexpressible_condition_preserved():
    text = "Nếu gần trường thì có thể trả tới 5 triệu"
    patch = fixture_patch(text, PROFILE, fresh_state())
    assert patch["operations"] == []
    assert patch["unresolved_notes"][0]["text"] == text


@pytest.mark.parametrize("value", ["4.5 triệu", "4,5 triệu", "4.500.000 đồng"])
def test_budget_decimal_and_vnd_notation_preserve_amount(value):
    patch = fixture_patch("Ngân sách tối đa " + value, PROFILE, fresh_state())
    pricing = patch["operations"][0]
    assert pricing["field"] == "budget.max" and pricing["value"] == 4_500_000


@pytest.mark.parametrize("text", ["Ngân sách tối đa 4 triệu", "Phải có chỗ để xe"])
def test_fixture_does_not_infer_hard_strength_from_words(text):
    patch = fixture_patch(text, PROFILE, fresh_state())
    assert all(operation["strength"] is None for operation in patch["operations"])
