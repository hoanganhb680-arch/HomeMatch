"""3. Quarantined Multimodal Intake & Scam Verifier (CaMeL Q-LLM: strictly ZERO write tools)."""

from __future__ import annotations

import re

from ..legal_tariffs import audit_electricity_rate, extract_metered_electricity_vnd
from ..listing_intake import parse_manual_listing_text
from ..vn_semantics import analyze_deposit_scam_risk
from .guardrail_critic import detect_prompt_injection
from .state import AgentNHI, SpecialistResult

# Flat electricity rate threshold flagging potential overcharging above EVN 5-tier ceiling.
_ELECTRICITY_RATE_RE = re.compile(
    r"(?:điện|dien)\s*[:\-]?\s*(\d+(?:[.,]\d+)?)\s*(?:k\b|nghìn|ngàn|đ|d)\s*/\s*(?:số|so|kwh|kw)",
    re.IGNORECASE,
)


def detect_deposit_scam(text: str | None) -> list[str]:
    """Detect Vietnamese rental deposit scam risk using compositional clause-level semantics."""
    return analyze_deposit_scam_risk(text)


def extract_electricity_unit_vnd(text: str | None) -> int | None:
    if not text:
        return None
    val = extract_metered_electricity_vnd(text)
    if val is not None:
        return val
    match = _ELECTRICITY_RATE_RE.search(text)
    if not match:
        return None
    raw = float(match.group(1).replace(",", "."))
    if raw < 100:
        return round(raw * 1000)
    return round(raw)


class QuarantinedIntakeAgent:
    """CaMeL Quarantined Agent: processes untrusted external data with ZERO write tools."""

    nhi: AgentNHI = "nhi:intake-agent"
    tools: tuple[str, ...] = ()  # Architectural invariant: 0 tools!

    def run(
        self,
        *,
        pasted_text: str | None = None,
        attached_listing: dict | None = None,
    ) -> SpecialistResult:
        flags: list[str] = []
        parsed: dict = {}
        ground_truth: list[int] = []
        summary_parts: list[str] = []

        if pasted_text and pasted_text.strip():
            inj, rule = detect_prompt_injection(pasted_text)
            if inj and rule:
                flags.append(f"prompt_injection_stripped:{rule}")
            intake = parse_manual_listing_text(pasted_text)
            parsed = dict(intake)
            # parse_manual_listing_text returns flat top-level keys (with fallback for nested dicts).
            extracted = (
                parsed.get("extracted") if isinstance(parsed.get("extracted"), dict) else parsed
            )
            rent_val = extracted.get("rent_vnd")
            if isinstance(rent_val, int) and rent_val > 0:
                ground_truth.append(rent_val)
                summary_parts.append(f"Giá thuê trích từ bài dán: {rent_val:,} đ/tháng.")
            room_fee = extracted.get("room_fee_vnd") or 0
            if isinstance(room_fee, int) and room_fee > 0:
                ground_truth.append(room_fee)
            person_fee = extracted.get("person_fee_vnd") or 0
            if isinstance(person_fee, int) and person_fee > 0:
                ground_truth.append(person_fee)
            elec_rate = extract_electricity_unit_vnd(pasted_text)
            if elec_rate is not None:
                parsed["electricity_unit_vnd"] = elec_rate
                evn_alert = audit_electricity_rate(elec_rate, occupants=1)
                if evn_alert is not None:
                    parsed["legal_alerts"] = [evn_alert]
                    flags.append(f"electricity_above_evn:{elec_rate}")
                    if elec_rate > 3_844:
                        flags.append(f"electricity_above_evn_max:{elec_rate}")
                    summary_parts.append(evn_alert["summary"])
                elif elec_rate > 3_844:
                    flags.append(f"electricity_above_evn_max:{elec_rate}")
                    summary_parts.append(
                        f"Cảnh báo giá điện {elec_rate:,} đ/kWh vượt trần bậc 5 EVN (3.844 đ/kWh chưa VAT)."
                    )
            scam_flags = detect_deposit_scam(pasted_text)
            if scam_flags:
                flags.extend(scam_flags)
                summary_parts.append(
                    "CẢNH BÁO RỦI RO LỪA ĐẢO ĐẶT CỌC: Tin đăng có dấu hiệu yêu cầu chuyển tiền/giữ phòng "
                    "trước khi xem thực tế. Tuyệt đối không chuyển khoản cọc trước khi xem nhà và xác minh chính chủ."
                )
            missing_fields = parsed.get("missing_fields") or []
            if missing_fields:
                summary_parts.append("Còn thiếu để xác minh: " + ", ".join(missing_fields) + ".")

        if attached_listing:
            title = str(attached_listing.get("title") or "")
            address = str(attached_listing.get("address") or "")
            for field_name, val in (("title", title), ("address", address)):
                inj, rule = detect_prompt_injection(val)
                if inj and rule:
                    flags.append(f"attached_{field_name}_injection:{rule}")
            rent = attached_listing.get("rent_vnd")
            if isinstance(rent, int) and rent > 0:
                ground_truth.append(rent)
                summary_parts.append(
                    f"Phòng đính kèm (dữ liệu ngoài) ghi giá thuê {rent:,} đ/tháng"
                    + (
                        f", phí phòng {attached_listing.get('room_fee_vnd', 0):,} đ."
                        if attached_listing.get("room_fee_vnd")
                        else "."
                    )
                )

        if flags:
            summary_parts.append(
                "Đã cách ly dấu hiệu bất thường trong nội dung tin ngoài (không tự ghi vào hồ sơ)."
            )

        return SpecialistResult(
            agent="intake",
            nhi=self.nhi,
            status="OK",
            provenance="untrusted_external",
            summary=" ".join(summary_parts)
            or "Đã kiểm định dữ liệu tin đăng ngoài trong hộp cát 0-tool.",
            data={
                "parsed": parsed,
                "attached_listing_id": (attached_listing or {}).get("id"),
                "safety_flags": flags,
                "write_tools_granted": 0,
            },
            ground_truth_vnd=sorted(set(ground_truth)),
        )
