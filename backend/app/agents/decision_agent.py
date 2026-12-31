"""4. Decision & Negotiation Advisor (Read-Only DB + 100% deterministic F04 math engine)."""

from __future__ import annotations

import re

from ..decision_support import DecisionScenario, OfferFacts, analyze_decision
from .state import AgentNHI, SpecialistResult

_OCCUPANTS_RE = re.compile(r"(?:ở\s*(?:ghép\s*)?|cho\s*)(\d+)\s*người", re.IGNORECASE)
_CAP_MILLION_RE = re.compile(
    r"(?:ngân\s*sách|trần|tối\s*đa|dưới)\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|tr\b|củ\b)",
    re.IGNORECASE,
)


def extract_what_if_overrides(text: str) -> dict:
    """Parse natural-language What-If parameters without mutating the F01 preference profile."""
    overrides: dict = {}
    occ_match = _OCCUPANTS_RE.search(text or "")
    if occ_match:
        val = int(occ_match.group(1))
        if 1 <= val <= 10:
            overrides["occupants"] = val
    cap_match = _CAP_MILLION_RE.search(text or "")
    if cap_match:
        num = float(cap_match.group(1).replace(",", "."))
        if 0.5 <= num <= 200:
            overrides["budget_cap_vnd"] = round(num * 1_000_000)
    return overrides


class DecisionAdvisorAgent:
    """Read-Only F04 advisor: runs deterministic math and drafts HITL landlord messages."""

    nhi: AgentNHI = "nhi:decision-agent"
    allowed_scopes: frozenset[str] = frozenset({"saved_offers:read", "decision:compute"})

    def __init__(self, saved_offers_service=None):
        self._saved_offers = saved_offers_service

    def run(
        self,
        *,
        owner_id: str,
        search_id: str,
        user_message: str,
        offers_override: list[OfferFacts] | None = None,
        profile_override: dict | None = None,
    ) -> SpecialistResult:
        what_if = extract_what_if_overrides(user_message)
        scenario_input = DecisionScenario(
            occupants=what_if.get("occupants", 1),
            budget_cap_vnd=what_if.get("budget_cap_vnd"),
        )

        if offers_override is not None:
            analysis = analyze_decision(
                offers_override,
                profile_override or {"profile": {"items": {}}},
                scenario=scenario_input if what_if else None,
            )
        elif self._saved_offers is not None:
            from ..saved_offers import DecisionRequest

            req = DecisionRequest(**what_if) if what_if else None
            analysis = self._saved_offers.analyze(owner_id, search_id, body=req)
        else:
            return SpecialistResult(
                agent="decision",
                nhi=self.nhi,
                status="SKIPPED",
                provenance="deterministic_tool",
                summary="Chưa có danh sách phòng đã lưu để so sánh tài chính F04.",
            )

        ranked = analysis.get("ranked_offers", [])
        if not ranked:
            return SpecialistResult(
                agent="decision",
                nhi=self.nhi,
                status="OK",
                provenance="deterministic_tool",
                summary="Bạn chưa lưu phòng nào trong đợt tìm này để so sánh F04.",
                data={"what_if": what_if, "analysis": analysis},
            )

        truth: set[int] = set()
        for row in ranked:
            cf = row.get("cashflow") or {}
            for k in (
                "rent_vnd",
                "high_month_floor_vnd",
                "combined_low_floor_vnd",
                "combined_high_floor_vnd",
                "per_person_monthly_floor_vnd",
                "move_in_cash_vnd",
            ):
                val = cf.get(k)
                if isinstance(val, int) and val > 0:
                    truth.add(val)
            regret = row.get("max_regret_vnd")
            if isinstance(regret, int) and regret > 0:
                truth.add(regret)
        if what_if.get("budget_cap_vnd"):
            truth.add(what_if["budget_cap_vnd"])

        top = ranked[0]
        top_cf = top.get("cashflow") or {}
        top_floor = top_cf.get("high_month_floor_vnd")
        minimax_id = analysis.get("minimax_regret_id")
        safest = next((r for r in ranked if r["saved_id"] == minimax_id), top)
        # analyze_decision returns "questions" (fallback "prioritized_questions" for legacy mocks).
        questions = analysis.get("questions") or analysis.get("prioritized_questions") or []
        top_q = questions[0] if questions else None
        legal_alerts = analysis.get("legal_alerts") or []
        smaa_rec_id = (analysis.get("smaa") or {}).get("recommended_id")
        smaa_rec = next((r for r in ranked if r["saved_id"] == smaa_rec_id), None)

        parts = []
        if what_if:
            parts.append(
                f"Mô phỏng What-If ({what_if.get('occupants', 1)} người, không sửa hồ sơ F01):"
            )
        if top_floor is not None:
            parts.append(
                f"Dẫn đầu hiện tại là “{top['title']}” với cận dưới {top_floor:,} đ/tháng."
            )
        if smaa_rec and smaa_rec["saved_id"] != top["saved_id"]:
            pct = (smaa_rec.get("smaa") or {}).get("rank1_acceptability_pct")
            pct_note = f" (xác suất Hạng #1 SMAA: {pct:.1f}%)" if pct is not None else ""
            parts.append(f"Lựa chọn cân bằng đa tiêu chí nhất là “{smaa_rec['title']}”{pct_note}.")
        if safest and safest["saved_id"] != top["saved_id"]:
            parts.append(f"Phương án an toàn nhất (Minimax Regret) là “{safest['title']}”.")
        if legal_alerts:
            parts.append(f"Cảnh báo pháp lý điện EVN: {legal_alerts[0]['summary']}")
        if top_q:
            parts.append(
                f"Câu hỏi ưu tiên #1 nên nhắn chủ nhà: {top_q['question']} "
                "(Lưu ý HITL: tự duyệt trước khi gửi và không chuyển cọc trước khi xem phòng thực tế)."
            )

        return SpecialistResult(
            agent="decision",
            nhi=self.nhi,
            status="OK",
            provenance="deterministic_tool",
            summary=" ".join(parts),
            data={
                "what_if": what_if,
                "minimax_regret_id": minimax_id,
                "smaa_recommended_id": smaa_rec_id,
                "top_question": top_q,
                "legal_alerts": legal_alerts,
                "ranked_count": len(ranked),
                "analysis": analysis,
            },
            ground_truth_vnd=sorted(truth),
        )
