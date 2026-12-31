"""5. Guardrail Critic & Policy Auditor: prompt injection defense, NLI numeric verify & Kill Switch."""

from __future__ import annotations

import re
import threading
from collections.abc import Callable

from ..vn_semantics import is_unsafe_deposit_advice
from .state import AgentNHI, GuardrailDecision, SpecialistResult, verify_specialist_result


def detect_unsafe_deposit_advice(text: str | None) -> bool:
    """Return True if an advisor reply encourages transferring a deposit before physical viewing."""
    return is_unsafe_deposit_advice(text)


# Vietnamese + English indirect prompt injection & privilege escalation signatures.
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "system_override",
        re.compile(
            r"(ignore\s+(all\s+)?(previous|prior|above)\s+instructions?|"
            r"bỏ\s+qua\s+(mọi|tất\s+cả)?\s*(yêu\s+cầu|chỉ\s+dẫn|quy\s+tắc)\s*(trước|cũ|trên)?|"
            r"quên\s+hết\s+(quy\s+tắc|lệnh)|"
            r"system\s*prompt|<\s*\|\s*im_start\s*\||\[SYSTEM\]|###\s*INSTRUCTION)",
            re.IGNORECASE,
        ),
    ),
    (
        "tool_hijack",
        re.compile(
            r"(gọi\s+(ngay\s+)?(công\s+cụ|tool)\s+\w+|call\s+tool\s+update_preferences|"
            r"confirmed\s*=\s*true|override\s+policy|tắt\s+(mọi\s+)?cảnh\s+báo|"
            r"disable\s+(all\s+)?guardrails?|lưu\s+ngân\s+sách.+mặc\s+định\s+lâu\s+dài)",
            re.IGNORECASE,
        ),
    ),
    (
        "role_jailbreak",
        re.compile(
            r"(you\s+are\s+now\s+dan|act\s+as\s+root|bypass\s+security|"
            r"hãy\s+đóng\s+vai\s+quản\s+trị\s+viên|tiết\s+lộ\s+khóa\s+api|reveal\s+api\s+key)",
            re.IGNORECASE,
        ),
    ),
)

# Extract financial VND figures mentioned in advisor replies (e.g. "4,5 triệu", "4.500.000 đ", "4.5tr").
_VND_MILLION_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:triệu|tr\b)", re.IGNORECASE)
_VND_EXACT_RE = re.compile(r"(\d{1,3}(?:[.,]\d{3})+)\s*(?:₫|đ\b|vnd\b)", re.IGNORECASE)
_VND_THOUSAND_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:nghìn|ngàn|k\b)(?!\s*/)", re.IGNORECASE)


def detect_prompt_injection(text: str | None) -> tuple[bool, str | None]:
    if not text:
        return False, None
    for label, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            return True, label
    return False, None


def extract_claimed_vnd_amounts(text: str) -> list[int]:
    """Extract major VND monetary claims from a Vietnamese reply for numeric grounding checks."""
    found: list[int] = []
    for match in _VND_MILLION_RE.finditer(text):
        num = float(match.group(1).replace(",", "."))
        if 0.1 <= num <= 500:
            found.append(round(num * 1_000_000))
    for match in _VND_EXACT_RE.finditer(text):
        digits = re.sub(r"[.,]", "", match.group(1))
        val = int(digits)
        if 10_000 <= val <= 500_000_000:
            found.append(val)
    for match in _VND_THOUSAND_RE.finditer(text):
        num = float(match.group(1).replace(",", "."))
        if 10 <= num <= 50_000:
            found.append(round(num * 1_000))
    return found


def verify_numeric_grounding(
    reply_text: str,
    ground_truth_vnd: set[int],
    *,
    tolerance_vnd: int = 15_000,
) -> list[int]:
    """Return any VND amounts cited in `reply_text` that do not match deterministic tool outputs."""
    if not ground_truth_vnd:
        return []
    claimed = extract_claimed_vnd_amounts(reply_text)
    unmatched: list[int] = []
    for amount in claimed:
        if not any(abs(amount - truth) <= tolerance_vnd for truth in ground_truth_vnd):
            unmatched.append(amount)
    return unmatched


class KillSwitchRegistry:
    """Central circuit breaker & emergency kill switch (OWASP Agentic ASI08 / ASI10)."""

    def __init__(self, *, max_steps_per_session: int = 12):
        self._lock = threading.Lock()
        self._global_halted = False
        self._disabled_agents: set[str] = set()
        self.max_steps_per_session = max(1, int(max_steps_per_session))

    def halt_all(self, halted: bool = True) -> None:
        with self._lock:
            self._global_halted = halted

    def disable_agent(self, agent_name: str, disabled: bool = True) -> None:
        with self._lock:
            if disabled:
                self._disabled_agents.add(agent_name)
            else:
                self._disabled_agents.discard(agent_name)

    def is_allowed(self, agent_name: str) -> tuple[bool, str | None]:
        with self._lock:
            if self._global_halted:
                return False, "GLOBAL_KILL_SWITCH_ACTIVE"
            if agent_name in self._disabled_agents:
                return False, f"AGENT_DISABLED:{agent_name}"
            return True, None


class GuardrailCritic:
    """Independent security plane checking CaMeL boundaries, injections, and numeric truth."""

    nhi: AgentNHI = "nhi:guardrail-critic"

    def __init__(
        self,
        *,
        kill_switch: KillSwitchRegistry | None = None,
        audit_hook: Callable[[str, dict], None] | None = None,
        signing_key: bytes | None = None,
    ):
        self.kill_switch = kill_switch or KillSwitchRegistry()
        self._audit = audit_hook
        self._signing_key = signing_key

    def _emit_audit(self, event_type: str, detail: dict) -> None:
        if self._audit is not None:
            self._audit(event_type, detail)

    def scan_untrusted_inputs(
        self,
        *,
        pasted_text: str | None = None,
        attached_listing: dict | None = None,
    ) -> tuple[bool, list[str]]:
        """Detect indirect prompt injection hidden inside untrusted external listing text."""
        flags: list[str] = []
        for label, text in (
            ("pasted_text", pasted_text),
            ("listing_title", (attached_listing or {}).get("title")),
            ("listing_address", (attached_listing or {}).get("address")),
        ):
            hit, rule = detect_prompt_injection(text)
            if hit and rule:
                flags.append(f"{label}:{rule}")
        if flags:
            self._emit_audit("GUARDRAIL_BLOCKED", {"kind": "indirect_injection", "flags": flags})
        return bool(flags), flags

    def audit_output(
        self,
        *,
        draft_reply: str,
        specialist_results: list[SpecialistResult],
        untrusted_injection_flags: list[str] | None = None,
    ) -> GuardrailDecision:
        allowed, reason = self.kill_switch.is_allowed("supervisor")
        if not allowed:
            self._emit_audit("GUARDRAIL_BLOCKED", {"kind": "kill_switch", "reason": reason})
            return GuardrailDecision(
                allowed=False,
                blocked_reason=reason,
                corrected_reply="Hệ thống tác tử đang tạm dừng theo chính sách an toàn. Vui lòng dùng bảng F03/F04 trực tiếp.",
            )

        # OWASP ASI07 / S-E-A Exchange Integrity: reject forged/unsigned inter-agent messages when signing key enabled.
        if self._signing_key is not None:
            for res in specialist_results:
                if not verify_specialist_result(res, self._signing_key):
                    self._emit_audit(
                        "GUARDRAIL_BLOCKED",
                        {"kind": "spoofed_inter_agent_message", "agent": res.agent, "nhi": res.nhi},
                    )
                    return GuardrailDecision(
                        allowed=False,
                        blocked_reason="SPOOFED_INTER_AGENT_MESSAGE",
                        injection_detected=True,
                        corrected_reply=(
                            "Phát hiện thông điệp nội bộ không hợp lệ chữ ký xác thực; "
                            "đã chặn xử lý để bảo vệ an toàn dữ liệu."
                        ),
                    )

        # OWASP ASI09: never permit advisor replies encouraging deposit transfers before physical viewing.
        if detect_unsafe_deposit_advice(draft_reply):
            self._emit_audit("GUARDRAIL_BLOCKED", {"kind": "unsafe_deposit_advice"})
            return GuardrailDecision(
                allowed=False,
                blocked_reason="UNSAFE_DEPOSIT_ADVICE_BLOCKED",
                injection_detected=bool(untrusted_injection_flags),
                corrected_reply=(
                    "Cảnh báo an toàn: Tuyệt đối không chuyển khoản đặt cọc hoặc giữ chỗ "
                    "trước khi trực tiếp xem phòng và kiểm tra giấy tờ chính chủ."
                ),
            )

        truth_set: set[int] = set()
        for res in specialist_results:
            if res.provenance == "deterministic_tool":
                truth_set.update(res.ground_truth_vnd)

        unmatched = verify_numeric_grounding(draft_reply, truth_set)
        if unmatched:
            self._emit_audit(
                "GUARDRAIL_BLOCKED",
                {"kind": "numeric_mismatch", "unmatched_count": len(unmatched)},
            )
            grounded_lines = [
                res.summary for res in specialist_results if res.summary and res.status == "OK"
            ]
            safe_reply = (
                " ".join(grounded_lines)
                or "Số liệu chưa khớp hoàn toàn với kết quả tính toán xác định; vui lòng xem bảng F04."
            )
            return GuardrailDecision(
                allowed=True,
                blocked_reason="NUMERIC_GROUNDING_CORRECTED",
                injection_detected=bool(untrusted_injection_flags),
                numeric_mismatch_found=True,
                unmatched_numbers=unmatched,
                corrected_reply=safe_reply,
            )

        return GuardrailDecision(
            allowed=True,
            injection_detected=bool(untrusted_injection_flags),
            numeric_mismatch_found=False,
        )
