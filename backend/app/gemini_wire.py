"""Gemini tool schemas. The service still validates the canonical F01 types."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .domain import Operation, Scope, UnresolvedNote, contains_quote
from .elicitation import Envelope, QuestionDirective, UserDirective

GEMINI_INSTRUCTIONS = """
Xác định riêng hai việc người thuê đang nhờ: chỉnh nhu cầu và lấy các tin thuê thực tế.
Trước hết trích vào listing_request_quote mệnh đề trong tin hiện tại nhờ hệ thống lấy tin.
Nếu chỉ biết họ muốn thuê ở đâu, muốn chi bao nhiêu hoặc đang nhờ tư vấn, để trống mục đó.
Việc bổ sung hồ sơ có thể diễn ra suốt cuộc trò chuyện mà chưa bao giờ giao việc tìm.
Nếu đang có pending_search và họ trả lời câu hỏi còn thiếu thì dùng CONTINUE.

Trước khi trích giá trị, xác định từng ý người thuê thực sự đặt, sửa, bỏ hoặc xác nhận.
Câu hỏi về một kịch bản, thị trường, trải nghiệm cũ hay nhu cầu người khác để nguyên hồ sơ.
Một con số cụ thể không phải là quyết định.
So sánh: cân nhắc phương án trả thêm để biết có lựa chọn gì → tư vấn, không ghi.
Người thuê chọn nâng giới hạn rồi hỏi có những loại nhà nào → ghi giới hạn đã chọn và trả lời.
Trích dẫn đủ mệnh đề để giữ được chủ thể, phủ định và ngữ cảnh. Mỗi operation và note có basis
riêng. STATED chỉ dùng khi chính mệnh đề dẫn chứng xác lập điều kiện thực tế. EXPLORATORY dành cho
ý đang hỏi thử, kể lại, giả định hoặc chưa xác nhận. Trong một tin có cả hai loại, chỉ gửi mục STATED.
Điều kiện thuê có hiệu lực dù phụ thuộc một điều kiện khác
được lưu dưới dạng ghi chú nếu catalog không biểu diễn được.

Gửi preference_patch dạng object trong GeminiReply để ghi nhu cầu và kết thúc trong một lần.
Patch dùng scope, operations, unresolved_notes như hợp đồng F01. Runtime cấp
expected_versions từ đúng bản hồ sơ vừa đưa vào quyết định này.
scope mặc định CURRENT_SEARCH nếu bỏ trống. PERSISTENT phải được gửi rõ cùng scope_evidence.
Mỗi operation có op (SET, CLEAR, MARK_INDIFFERENT, RESET_TO_DEFAULT), field từ danh mục,
evidence_text, và scope_evidence khi lưu PERSISTENT. SET nhận value với kiểu và đơn vị
của field và strength (HARD, SOFT hoặc null), hoặc relative_delta kèm expected_base.
Nêu nơi muốn thuê hay loại nhà chưa thể hiện mức độ bắt buộc. Bỏ strength khi chưa rõ.
Sau khi xác định tiêu chí thực tế, phân biệt cận và mức nhắm tới. Giới hạn cao nhất người thuê
chấp nhận là budget.max với strength HARD. Giá mong muốn còn linh hoạt là budget.target với
strength SOFT nếu họ thể hiện sự linh hoạt. Khi đang trả lời câu hỏi về trần, dùng căn cứ cuộc
hội thoại để quyết định mức độ. Đừng biến giá trong một câu hỏi giả định thành giới hạn.
Mỗi note có text, evidence_text và scope_evidence nếu lưu PERSISTENT.
Các trường ngày dùng {start, end?, precision, flexible?, original_text?, timezone?}
với ngày ISO và precision DAY, RANGE, MONTH hoặc PART_OF_MONTH. Khoảng thuê dùng
{min_months,max_months}. Ưu tiên dùng {order?,weights?} với mã trường trong danh mục.

Khi tin hiện tại nêu rõ tiêu chí thuê thực tế của chính người dùng và giá trị mới,
hãy điền preference_patch cho những mục rõ nghĩa trước khi kết thúc, kể cả khi còn
thiếu các tiêu chí khác. Ví dụ minh họa: người thuê nêu khu vực và trần tiền thuê
trong một tin → gửi một batch gồm location.area và budget.max theo scope người dùng
đã chọn, mặc định CURRENT_SEARCH. Nếu họ chỉ hỏi về khu vực hoặc giá trong ví dụ,
trả lời câu hỏi đó. Để runtime báo kết quả lưu từ receipt.
Kết thúc bằng GeminiReply. Luôn quyết định search_decision trước khi viết câu trả lời.
REQUEST_LISTINGS chỉ khi người thuê yêu cầu HomeMatch đọc các tin thuê thực tế.
Hỏi thị trường, hỏi kết quả sẽ khác thế nào hoặc chỉ đặt tiêu chí là KEEP_SEARCH_STATE.
Khi có yêu cầu tìm, điền search_timing. USE_AVAILABLE_CRITERIA khi họ muốn bắt đầu ở lượt này,
kể cả khi chưa nói đủ tiêu chí. COLLECT_REQUIRED_CRITERIA khi họ để hệ thống hỏi điều còn thiếu.
Ví dụ: người thuê muốn xem những kết quả có thể tìm được trước rồi bổ sung chi tiết sau
→ REQUEST_LISTINGS và USE_AVAILABLE_CRITERIA. Quyết định thời điểm theo lời người dùng.
CONTINUE nếu họ đang trả lời để tiếp tục yêu cầu đang chờ. POSTPONE đóng yêu cầu chờ khi họ muốn
dời việc tìm sang dịp khác, kể cả khi họ chỉ nói thời điểm. Runtime xác nhận hoãn, không đặt lịch.
KEEP_SEARCH_STATE giữ nguyên cả yêu cầu đang chờ,
chỉ dùng khi tin hiện tại không ảnh hưởng việc tìm. Hãy xét tin mới trong ngữ cảnh state.pending_search.
REQUEST_LISTINGS luôn cần listing_request_quote nguyên văn, kể cả khi chỉ có một đoạn.
CONTINUE và POSTPONE dùng search_evidence_segment khi có nhiều đoạn.
Runtime sẽ hỏi thông tin thiếu hoặc thông báo quyết định. Để questions rỗng trong các trường hợp này.
directive chỉ dùng cho STOP_QUESTIONS, RESUME_QUESTIONS, SKIP_REMAINDER, với evidence_segment.
Quyền hỏi và việc tìm độc lập. Nếu người thuê quyết định cả hai cùng lượt, điền cả hai chỉ thị.
Với KEEP_SEARCH_STATE, reply_text là phần trả lời, từng câu hỏi nằm trong questions với text,
kind (CORE, CLARIFY, CONTEXTUAL, DISCOVERY), field nếu có và proposed_value nếu cần.
Nếu người dùng chỉ kể lại chuyện trước đây và không yêu cầu tư vấn tìm nhà, xác nhận
ngắn gọn, để questions rỗng. Khi có chỉ thị dừng, cũng để questions rỗng. Backend tạo metadata handoff.
elicitation_action có thể là UNCHANGED, CONTINUE, PAUSE, SUFFICIENT; skip/defer dùng mã field.
stop_reason dùng TOPIC_CHANGED, CORE_SUFFICIENT hoặc NO_RELEVANT_FIELDS khi phù hợp với
elicitation_action. Không cần stop_reason khi đã gửi directive dừng, bỏ qua hoặc handoff.
Nếu cần đọc hồ sơ hoặc memory, gọi get_preferences riêng rồi đợi kết quả. Chỉ dùng
update_preferences với payload_json nếu thật sự cần đọc kết quả ghi trước khi quyết định.
Không gửi cùng một patch trong cả hai chỗ. Để runtime kiểm tra receipt và viết lời xác nhận.
Nếu đang chờ trần tiền thuê, hiểu con số người dùng trả lời
theo câu hỏi đó và ghi vào budget.max khi họ nêu một giới hạn rõ.
"""

QUESTION_MARKS = "?？"


def gemini_generation_schema(schema: dict) -> dict:
    """Keep structural choices for generation; F01 validates bounds before every write."""
    constraints = {
        "minItems",
        "maxItems",
        "minimum",
        "maximum",
        "minLength",
        "maxLength",
        "format",
        "default",
        "title",
    }

    def project(node):
        if isinstance(node, list):
            return [project(item) for item in node]
        if isinstance(node, dict):
            return {
                key: {name: project(item) for name, item in child.items()}
                if key in {"properties", "$defs"}
                else project(child)
                for key, child in node.items()
                if key not in constraints
            }
        return node

    result = project(schema)
    result["propertyOrdering"] = list(result["properties"])
    if "listing_request_quote" in result["properties"]:
        # Require an explicit null or quote on new provider responses. Stored checkpoints
        # from older versions remain readable without this provider-only requirement.
        result["required"] = list(
            dict.fromkeys([*result.get("required", []), "listing_request_quote"])
        )
    return result


SEARCH_DIRECTIVES = {
    "REQUEST_LISTINGS": "REQUEST_SEARCH",
    "CONTINUE": "CONTINUE_SEARCH",
    "POSTPONE": "DEFER_SEARCH",
}
PreferenceBasis = Literal["STATED", "EXPLORATORY"]
BASIS_DESCRIPTION = (
    "Classify this evidence before extracting a value. STATED means the user adopted this "
    "specific criterion. EXPLORATORY means comparison, hypothetical, historical, or unconfirmed."
)


class GeminiObject(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GeminiWrite(GeminiObject):
    payload_json: str = Field(
        description="JSON containing the Gemini preference patch with a basis for every operation and note."
    )


class GeminiQuestion(GeminiObject):
    text: str
    kind: str
    field: str | None = None
    proposed_value: str | None = None


class GeminiOperation(Operation):
    basis: PreferenceBasis = Field(description=BASIS_DESCRIPTION)


class GeminiNote(UnresolvedNote):
    basis: PreferenceBasis = Field(description=BASIS_DESCRIPTION)


class GeminiTurnPatch(GeminiObject):
    scope: Scope = Scope.CURRENT_SEARCH
    operations: list[GeminiOperation] = Field(max_length=64)
    unresolved_notes: list[GeminiNote] = Field(default_factory=list, max_length=12)

    def contains_exploration(self):
        return any(
            item.basis == "EXPLORATORY" for item in (*self.operations, *self.unresolved_notes)
        )

    def stated_changes(self):
        def stated(items):
            return [
                item.model_dump(mode="json", exclude={"basis"}, exclude_none=True)
                for item in items
                if item.basis == "STATED"
            ]

        operations = stated(self.operations)
        notes = stated(self.unresolved_notes)
        if operations or notes:
            return {"scope": self.scope.value, "operations": operations, "unresolved_notes": notes}
        return None


class GeminiReply(GeminiObject):
    """Identify what the renter is asking for, extract their preferences, then compose the reply."""

    listing_request_quote: str | None = Field(
        default=None,
        description="Current user's verbatim request to retrieve real listings. Return null for a preference statement, advice, or an answer to a pending question. Decide this before search timing.",
    )
    search_decision: Literal["REQUEST_LISTINGS", "CONTINUE", "POSTPONE", "KEEP_SEARCH_STATE"] = (
        Field(
            description="REQUEST_LISTINGS asks for actual listings, with search_timing. CONTINUE answers a pending search question. POSTPONE requests a delay or cancels. KEEP_SEARCH_STATE covers profile edits or questions that do not ask for actual listings.",
        )
    )
    search_timing: Literal["USE_AVAILABLE_CRITERIA", "COLLECT_REQUIRED_CRITERIA"] | None = Field(
        default=None,
        description="What timing did the user request, independent of which fields are filled? USE_AVAILABLE_CRITERIA when they ask to run now or fill details later. The backend can search with an empty profile. COLLECT_REQUIRED_CRITERIA when they make an ordinary request without asking to start immediately.",
    )
    search_evidence_segment: int | None = Field(
        default=None,
        description="One-based current-message segment supporting a change to search state. Required when there are multiple segments.",
    )
    preference_patch: GeminiTurnPatch | None = Field(
        default=None,
        description="Preference changes grounded in this user's current message. Leave empty when no change is needed.",
    )
    reply_text: str = Field(description="Reply text without questions.")
    questions: list[GeminiQuestion] = Field(
        default_factory=list, description="Questions with metadata. Empty for an acknowledgment."
    )
    directive: Literal["STOP_QUESTIONS", "RESUME_QUESTIONS", "SKIP_REMAINDER"] | None = None
    evidence_segment: int | None = Field(
        default=None,
        description="One-based segment in the current user message that grounds the directive.",
    )
    elicitation_action: str = "UNCHANGED"
    stop_reason: str | None = None
    skipped_fields: list[str] = Field(default_factory=list)
    deferred_fields: list[str] = Field(default_factory=list)
    claims_profile_write: bool = False

    @model_validator(mode="before")
    @classmethod
    def load_legacy_decision(cls, data):
        if not isinstance(data, dict):
            return data
        match data.get("search_decision"):
            case "START":
                return {**data, "search_decision": "REQUEST_LISTINGS"}
            case "NONE":
                return {**data, "search_decision": "KEEP_SEARCH_STATE"}
            case "SEARCH_NOW":
                return {
                    **data,
                    "search_decision": "REQUEST_LISTINGS",
                    "search_timing": "USE_AVAILABLE_CRITERIA",
                }
        return data

    def envelope(self, segments: list[str]) -> Envelope:
        search_kind = SEARCH_DIRECTIVES.get(self.search_decision)
        if (
            self.search_decision == "REQUEST_LISTINGS"
            and self.search_timing == "USE_AVAILABLE_CRITERIA"
        ):
            search_kind = "HANDOFF"
        if search_kind:
            segment = self.search_evidence_segment
            if self.search_decision == "REQUEST_LISTINGS" and segment is None:
                matches = [
                    i
                    for i, text in enumerate(segments, 1)
                    if contains_quote(text, self.listing_request_quote)
                ]
                if len(matches) == 1:
                    segment = matches[0]
            if segment is None and len(segments) == 1:
                segment = 1
            if segment is None or not 1 <= segment <= len(segments):
                raise ValueError("search evidence does not reference a current message segment")
            evidence = segments[segment - 1]
            if self.search_decision == "REQUEST_LISTINGS":
                if not contains_quote(evidence, self.listing_request_quote):
                    # A preference patch is independent. Suppress the unsupported action and
                    # its generated confirmation, while preserving a separately grounded stop.
                    return Envelope(
                        reply_text="Mình đã hiểu.", user_directive=self.question_directive(segments)
                    )
                evidence = self.listing_request_quote
            return Envelope(
                reply_text="Mình đã hiểu.",
                user_directive=UserDirective(kind=search_kind, evidence_text=evidence),
                question_control=self.question_directive(segments),
                handoff_requested=search_kind == "HANDOFF",
            )
        if self.search_evidence_segment is not None:
            raise ValueError("search evidence requires a search decision")
        directive = self.question_directive(segments)
        texts = [
            question.text.strip().rstrip(QUESTION_MARKS).rstrip() for question in self.questions
        ]
        if any(not text or any(mark in text for mark in QUESTION_MARKS) for text in texts):
            raise ValueError("each question must contain one question")
        reply_text = self.reply_text.strip()
        if any(mark in reply_text for mark in QUESTION_MARKS):
            reply_text = " ".join(
                segment
                for segment in message_segments(reply_text)
                if not any(mark in segment for mark in QUESTION_MARKS)
            )
        questions = [q.model_dump(exclude={"text"}) for q in self.questions]
        return Envelope.model_validate(
            {
                "reply_text": " ".join(
                    ([reply_text] if reply_text else []) + [text + "?" for text in texts]
                ),
                "questions": questions,
                "question_fields": [q.field for q in self.questions if q.field],
                "user_directive": directive,
                "claims_profile_write": self.claims_profile_write,
                "elicitation_update": {
                    "action": self.elicitation_action,
                    "stop_reason": self.stop_reason,
                    "skipped_fields": self.skipped_fields,
                    "deferred_fields": self.deferred_fields,
                },
            }
        )

    def question_directive(self, segments: list[str]) -> QuestionDirective | None:
        if self.directive:
            if self.evidence_segment is None or not 1 <= self.evidence_segment <= len(segments):
                raise ValueError("directive evidence does not reference a current message segment")
            return QuestionDirective(
                kind=self.directive, evidence_text=segments[self.evidence_segment - 1]
            )
        if self.evidence_segment is not None:
            raise ValueError("directive evidence requires a directive")
        return None


def message_segments(text: str) -> list[str]:
    # Only find text boundaries. The model decides what each segment means.
    return [part for piece in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if (part := piece.strip())]
