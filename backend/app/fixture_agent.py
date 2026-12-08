"""Scripted, exact offline scenarios. Free-text interpretation belongs to the live model."""

from .elicitation import Envelope, Question, Update, UserDirective, control, eligible, missing

VALUES = {
    "Ngân sách khoảng 4 triệu": ("budget.target", 4_000_000),
    "Tầm 3 triệu": ("budget.target", 3_000_000),
    "Tối đa 4 triệu": ("budget.max", 4_000_000),
    "Ngân sách tối đa 4 triệu": ("budget.max", 4_000_000),
    "Tôi muốn dưới 4 triệu, studio là gì?": ("budget.max", 4_000_000),
    "Ngân sách tối đa 4.5 triệu": ("budget.max", 4_500_000),
    "Ngân sách tối đa 4,5 triệu": ("budget.max", 4_500_000),
    "Ngân sách tối đa 4.500.000 đồng": ("budget.max", 4_500_000),
    "Tôi muốn ở gần trường": ("location.anchor", "trường"),
    "Tôi đang tìm một căn studio": ("property_type", ["STUDIO"]),
    "Tôi muốn thuê studio, đừng đặt làm mặc định.": ("property_type", ["STUDIO"]),
    "Tôi cần chỗ để xe": ("amenities.parking", True),
    "Phải có chỗ để xe": ("amenities.parking", True),
    "Ngân sách tối đa 4 triệu, hãy lưu cho những lần sau.": ("budget.max", 4_000_000),
}
SCOPE_QUOTES = {
    "Ngân sách tối đa 4 triệu, hãy lưu cho những lần sau.": "hãy lưu cho những lần sau.",
}
DIRECTIVES = {
    "Đừng hỏi nữa": "STOP_QUESTIONS",
    "Tiếp tục hỏi": "RESUME_QUESTIONS",
    "Tìm ngay": "HANDOFF",
    "Tìm ngay cho tôi": "HANDOFF",
    "Bỏ qua hết": "SKIP_REMAINDER",
}
NOTE = "Nếu gần trường thì có thể trả tới 5 triệu"
STUDIO_QUESTION = "Tôi muốn dưới 4 triệu, studio là gì?"
CORE_QUESTIONS = {
    "location.area": "Bạn muốn tìm nhà ở khu vực nào?",
    "budget.target": "Ngân sách mong muốn của bạn là bao nhiêu?",
    "property_type": "Bạn muốn thuê loại nhà nào?",
}


def fixture_patch(text, profile, state):
    key = text.strip()
    item = VALUES.get(key)
    if key == "Có":
        pending = state["pending_questions"]
        if (
            len(pending) == 1
            and pending[0]["field"] == "living_rules.pets"
            and pending[0]["proposed_value"] == "CAT"
        ):
            item = ("living_rules.pets", ["CAT"])
    if item is None and key != NOTE:
        return None
    quote = SCOPE_QUOTES.get(key)
    return {
        "scope": "PERSISTENT" if quote else "CURRENT_SEARCH",
        "expected_versions": profile["versions"],
        "operations": [
            {
                "field": item[0],
                "op": "SET",
                "value": item[1],
                "strength": None,
                "evidence_text": key,
                "scope_evidence": quote,
            }
        ]
        if item
        else [],
        "unresolved_notes": [{"text": key, "evidence_text": key}] if key == NOTE else [],
    }


def fixture_reply(text, profile, previous):
    key = text.strip()
    kind = DIRECTIVES.get(key)
    directive = UserDirective(kind=kind, evidence_text=key) if kind else None
    if kind == "HANDOFF":
        return Envelope(
            reply_text="Mình đã ghi nhận yêu cầu chuyển sang tìm nhà.",
            user_directive=directive,
            handoff_requested=True,
        )
    state = control(previous, text, directive)
    if state["mode"] == "PAUSED":
        return Envelope(reply_text="Mình sẽ dừng hỏi thêm.", user_directive=directive)
    if key == STUDIO_QUESTION:
        return Envelope(
            reply_text="Studio là căn hộ có khu ngủ và sinh hoạt chung trong một không gian."
        )
    if key == "Tôi có mèo" and "living_rules.pets" in eligible(profile, state):
        return Envelope(
            reply_text="Bạn có định mang mèo đến nhà mới không?",
            questions=[Question(kind="CLARIFY", field="living_rules.pets", proposed_value="CAT")],
            question_fields=["living_rules.pets"],
        )
    if key in VALUES or key in {"Xin chào", "Tiếp tục hỏi", "Có", NOTE}:
        allowed = eligible(profile, state)
        candidate = next((field for field in missing(profile, state) if field in allowed), None)
        if candidate:
            return Envelope(
                reply_text=CORE_QUESTIONS[candidate],
                questions=[Question(kind="CORE", field=candidate)],
                question_fields=[candidate],
                elicitation_update=Update(action="CONTINUE"),
                user_directive=directive,
            )
    if key in VALUES or key in {"Có", "Tiếp tục hỏi", NOTE}:
        return Envelope(
            reply_text="Bạn có thể xem hoặc sửa nhu cầu trong hồ sơ.", user_directive=directive
        )
    return Envelope(
        reply_text="Chế độ mẫu hỗ trợ các câu gợi ý. Bạn cũng có thể sửa nhu cầu trong hồ sơ."
    )
