"""Typed LangGraph 1.2 state, Non-Human Identities (NHI), and provenance tags."""

from __future__ import annotations

import hashlib
import hmac
import json
import operator
from typing import Annotated, Any, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

AgentNHI = Literal[
    "nhi:supervisor",
    "nhi:pref-agent",
    "nhi:research-agent",
    "nhi:intake-agent",
    "nhi:decision-agent",
    "nhi:guardrail-critic",
]

Provenance = Literal["user_verified", "deterministic_tool", "untrusted_external"]

NHI_SCOPES: dict[AgentNHI, frozenset[str]] = {
    "nhi:supervisor": frozenset(),  # Privileged Read-Only router; never calls DB write tools.
    "nhi:pref-agent": frozenset({"profile:read", "profile:write"}),
    "nhi:research-agent": frozenset({"snapshot:read", "catalog:read", "catalog:write"}),
    "nhi:intake-agent": frozenset(),  # CaMeL Q-LLM: strictly ZERO tool scopes!
    "nhi:decision-agent": frozenset({"saved_offers:read", "decision:compute"}),
    "nhi:guardrail-critic": frozenset({"audit:write"}),
}


class SpecialistResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: Literal["preference", "research", "intake", "decision"]
    nhi: AgentNHI
    status: Literal["OK", "INPUT_REQUIRED", "BLOCKED", "SKIPPED"] = "OK"
    provenance: Provenance = "deterministic_tool"
    summary: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    ground_truth_vnd: list[int] = Field(default_factory=list)
    input_required_prompt: str | None = None
    input_required_options: list[str] = Field(default_factory=list)
    signature: str | None = None


def _specialist_payload_bytes(res: SpecialistResult) -> bytes:
    canonical = {
        "agent": res.agent,
        "nhi": res.nhi,
        "status": res.status,
        "provenance": res.provenance,
        "summary": res.summary,
        "ground_truth_vnd": res.ground_truth_vnd,
    }
    return json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def sign_specialist_result(res: SpecialistResult, key: bytes) -> SpecialistResult:
    """Attach an HMAC-SHA256 signature proving inter-agent authenticity (OWASP ASI07)."""
    sig = hmac.new(key, _specialist_payload_bytes(res), hashlib.sha256).hexdigest()
    return res.model_copy(update={"signature": sig})


def verify_specialist_result(res: SpecialistResult, key: bytes) -> bool:
    """Verify inter-agent HMAC-SHA256 signature; returns False on missing or forged signatures."""
    if not res.signature or not isinstance(res.signature, str):
        return False
    expected = hmac.new(key, _specialist_payload_bytes(res), hashlib.sha256).hexdigest()
    return hmac.compare_digest(res.signature, expected)


class GuardrailDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool = True
    blocked_reason: str | None = None
    injection_detected: bool = False
    numeric_mismatch_found: bool = False
    unmatched_numbers: list[int] = Field(default_factory=list)
    corrected_reply: str | None = None


class HomeMatchGraphState(TypedDict, total=False):
    owner_id: str
    search_id: str
    user_message: str
    pasted_text: str | None
    attached_listing_untrusted: dict[str, Any] | None
    routes: list[str]
    specialist_results: Annotated[list[SpecialistResult], operator.add]
    draft_reply: str
    final_reply: str
    agent_stages: list[dict[str, Any]]
    guardrail: GuardrailDecision
    input_required: dict[str, Any] | None
