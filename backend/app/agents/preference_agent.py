"""1. Preference & Elicitation Agent (NHI: nhi:pref-agent; strictly user-verified evidence only)."""

from __future__ import annotations

from ..elicitation import current_dialogue_state, fresh_state
from ..fixture_agent import fixture_patch
from ..grounding_v2 import (
    extract_structured_soft_constraints,
    normalize_vietnamese_budget_slang,
)
from .state import AgentNHI, SpecialistResult


class PreferenceSpecialistAgent:
    """Extracts user-verified preference proposals; never trusts external listing text as evidence."""

    nhi: AgentNHI = "nhi:pref-agent"
    allowed_scopes: frozenset[str] = frozenset({"profile:read", "profile:write"})

    def __init__(self, preferences_service=None):
        self._preferences = preferences_service

    @staticmethod
    def analyze_utterance(user_message: str) -> dict:
        """Apply Tier-2 Vietnamese slang normalization & structured soft-constraint extraction."""
        normalized_budget = normalize_vietnamese_budget_slang(user_message)
        soft_candidates: list[dict] = []
        lowered = (user_message or "").casefold()
        for cue in (
            "yên tĩnh",
            "làm remote",
            "thoát hiểm",
            "pccc",
            "sạc xe điện",
            "nhiều nắng",
            "không ngập",
            "tránh tầng hầm",
        ):
            if cue in lowered:
                soft_candidates.append({"text": user_message.strip(), "strength": "SOFT"})
                break
        return {
            "normalized_budget_vnd": normalized_budget,
            "structured_soft_constraints": extract_structured_soft_constraints(soft_candidates),
        }

    def run(
        self,
        *,
        owner_id: str,
        search_id: str,
        user_message: str,
    ) -> SpecialistResult:
        if self._preferences is None:
            return SpecialistResult(
                agent="preference",
                nhi=self.nhi,
                status="SKIPPED",
                provenance="user_verified",
                summary="",
            )

        profile = self._preferences.read(owner_id, search_id)
        if profile is None:
            return SpecialistResult(
                agent="preference",
                nhi=self.nhi,
                status="BLOCKED",
                provenance="user_verified",
                summary="Không có quyền truy cập hồ sơ nhu cầu.",
            )
        state = current_dialogue_state(profile, fresh_state())
        proposed = fixture_patch(user_message, profile, state)
        enriched = self.analyze_utterance(user_message)
        ops = (proposed or {}).get("operations", [])
        if ops:
            fields = [op["field"] for op in ops if "field" in op]
            return SpecialistResult(
                agent="preference",
                nhi=self.nhi,
                status="OK",
                provenance="user_verified",
                summary=f"Đã ghi nhận đề xuất cập nhật {len(ops)} tiêu chí từ lời nhắn người dùng ({', '.join(fields)}).",
                data={"proposed_patch": proposed, "fields": fields, **enriched},
            )
        return SpecialistResult(
            agent="preference",
            nhi=self.nhi,
            status="OK",
            provenance="user_verified",
            summary="Lượt này không phát sinh thay đổi tiêu chí hồ sơ F01.",
            data={"proposed_patch": None, "fields": [], **enriched},
        )
