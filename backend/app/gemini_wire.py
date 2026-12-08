"""Gemini tool schemas. The service still validates the canonical F01 types."""

import re

from pydantic import BaseModel, ConfigDict, Field

from .elicitation import Envelope, UserDirective

GEMINI_INSTRUCTIONS = """
Với Gemini, update_preferences nhận payload_json là chuỗi JSON duy nhất.
Bên trong dùng scope, expected_versions, operations, unresolved_notes như hợp đồng F01.
Mỗi operation có op (SET, CLEAR, MARK_INDIFFERENT, RESET_TO_DEFAULT), field từ danh mục,
evidence_text, và scope_evidence khi lưu PERSISTENT. SET nhận value với kiểu và đơn vị
của field và strength (HARD, SOFT hoặc null), hoặc relative_delta kèm expected_base.
Mỗi note có text, evidence_text và scope_evidence nếu lưu PERSISTENT.
Các trường ngày dùng {start, end?, precision, flexible?, original_text?, timezone?}
với ngày ISO và precision DAY, RANGE, MONTH hoặc PART_OF_MONTH. Khoảng thuê dùng
{min_months,max_months}. Ưu tiên dùng {order?,weights?} với mã trường trong danh mục.

Khi tin hiện tại nêu rõ tiêu chí thuê thực tế của chính người dùng và giá trị mới,
hãy gọi update_preferences cho những mục rõ nghĩa trước khi kết thúc, kể cả khi còn
thiếu các tiêu chí khác. Ví dụ minh họa: người thuê nêu khu vực và trần tiền thuê
trong một tin → gửi một batch gồm location.area và budget.max theo scope người dùng
đã chọn, mặc định CURRENT_SEARCH. Nếu họ chỉ hỏi về khu vực hoặc giá trong ví dụ,
trả lời câu hỏi đó. Để runtime báo kết quả lưu từ receipt.
Kết thúc bằng công cụ phản hồi GeminiReply. Với chỉ thị của chính người dùng, đặt directive
là STOP_QUESTIONS, RESUME_QUESTIONS, SKIP_REMAINDER hoặc HANDOFF và evidence_segment
là ID của đoạn nguyên văn tương ứng trong current_message_segments. Bỏ cả hai nếu không có
chỉ thị. reply_text chỉ chứa phần trả lời. Đưa từng câu hỏi vào questions với text,
kind (CORE, CLARIFY, CONTEXTUAL, DISCOVERY), field nếu có và proposed_value nếu cần.
Nếu người dùng chỉ kể lại chuyện trước đây và không yêu cầu tư vấn tìm nhà, xác nhận
ngắn gọn, để questions rỗng. Khi có chỉ thị dừng, cũng để questions rỗng. Backend tạo metadata handoff.
elicitation_action có thể là UNCHANGED, CONTINUE, PAUSE, SUFFICIENT; skip/defer dùng mã field.
stop_reason dùng TOPIC_CHANGED, CORE_SUFFICIENT hoặc NO_RELEVANT_FIELDS khi phù hợp với
elicitation_action. Không cần stop_reason khi đã gửi directive dừng, bỏ qua hoặc handoff.
Nếu cần đọc hồ sơ hoặc memory, gọi get_preferences riêng rồi đợi kết quả. Một lần trả lời
có thể gửi một update_preferences và GeminiReply cùng nhau nếu đã có đủ dữ liệu để trả lời.
"""

QUESTION_MARKS = "?？"


class GeminiObject(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GeminiWrite(GeminiObject):
    payload_json: str = Field(
        description="JSON text containing the canonical F01 preference patch."
    )


class GeminiQuestion(GeminiObject):
    text: str
    kind: str
    field: str | None = None
    proposed_value: str | None = None


class GeminiReply(GeminiObject):
    """Finish the turn with conversation text, questions, and optional grounded directive."""

    reply_text: str = Field(description="Reply text without questions.")
    questions: list[GeminiQuestion] = Field(
        default_factory=list, description="Questions with metadata. Empty for an acknowledgment."
    )
    directive: str | None = None
    evidence_segment: int | None = None
    elicitation_action: str = "UNCHANGED"
    stop_reason: str | None = None
    skipped_fields: list[str] = Field(default_factory=list)
    deferred_fields: list[str] = Field(default_factory=list)
    claims_profile_write: bool = False

    def envelope(self, segments: list[str]) -> Envelope:
        directive = None
        if self.directive:
            if self.evidence_segment is None or not 1 <= self.evidence_segment <= len(segments):
                raise ValueError("directive evidence does not reference a current message segment")
            directive = UserDirective(
                kind=self.directive, evidence_text=segments[self.evidence_segment - 1]
            )
        elif self.evidence_segment is not None:
            raise ValueError("directive evidence requires a directive")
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
                "handoff_requested": bool(directive and directive.kind == "HANDOFF"),
                "claims_profile_write": self.claims_profile_write,
                "elicitation_update": {
                    "action": self.elicitation_action,
                    "stop_reason": self.stop_reason,
                    "skipped_fields": self.skipped_fields,
                    "deferred_fields": self.deferred_fields,
                },
            }
        )


def message_segments(text: str) -> list[str]:
    # Only find text boundaries. The model decides what each segment means.
    return [part for piece in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if (part := piece.strip())]
