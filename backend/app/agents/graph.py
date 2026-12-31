"""0. Supervisor & Persona Router + LangGraph 1.2 StateGraph (Orchestrator-Workers with Send API)."""

from __future__ import annotations

import re
import secrets
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from ..telemetry import GenAITelemetry
from .decision_agent import DecisionAdvisorAgent
from .guardrail_critic import GuardrailCritic, KillSwitchRegistry
from .intake_agent import QuarantinedIntakeAgent
from .preference_agent import PreferenceSpecialistAgent
from .research_agent import ResearchGeoAgent
from .state import AgentNHI, HomeMatchGraphState, SpecialistResult, sign_specialist_result

_DECISION_RE = re.compile(
    r"(so\s*sánh|an\s*toàn|minimax|phí\s*ẩn|tổng\s*chi|hỏi\s*chủ\s*nhà|what[\s-]*if|"
    r"nếu\s*ở\s*\d+\s*người|vượt\s*trần|phân\s*tích\s*(rủi\s*ro|tài\s*chính))",
    re.IGNORECASE,
)
_RESEARCH_RE = re.compile(
    r"(tìm\s*(phòng|nhà|studio|căn\s*hộ|tin)|kho\s*phòng|gợi\s*ý\s*phòng|có\s*phòng\s*nào)",
    re.IGNORECASE,
)
_PREF_RE = re.compile(
    r"(ngân\s*sách|tối\s*đa|dưới\s*\d|tầm\s*\d|muốn\s*thuê|cần\s*(phòng|studio|căn\s*hộ)|"
    r"không\s*chung\s*chủ|điều\s*hòa|ban\s*công|mặc\s*định\s*lâu\s*dài|đổi\s*sang)",
    re.IGNORECASE,
)
_AREA_HINT_RE = re.compile(
    r"(?:ở|tại|khu\s*vực|gần)\s+([A-ZÀ-Ỹ][A-Za-zÀ-ỹ0-9-]+(?:\s+[A-ZÀ-Ỹ][A-Za-zÀ-ỹ0-9-]+){0,3})",
    re.UNICODE,
)


def classify_routes(state: HomeMatchGraphState) -> list[str]:
    """Deterministic fast intent router selecting 1+ specialist agents for parallel fan-out."""
    text = state.get("user_message") or ""
    pasted = state.get("pasted_text")
    attached = state.get("attached_listing_untrusted")
    routes: list[str] = []

    # Any untrusted pasted post or external attached listing MUST pass through Quarantined Intake!
    if (pasted and pasted.strip()) or attached:
        routes.append("intake")
    if _DECISION_RE.search(text) or attached:
        routes.append("decision")
    if _RESEARCH_RE.search(text):
        routes.append("research")
    # Never route untrusted attachment alone into preference writes unless user explicitly states criteria.
    if _PREF_RE.search(text) and not (attached and not _PREF_RE.search(text)):
        routes.append("preference")
    if not routes:
        routes.append("preference")
    return list(dict.fromkeys(routes))


class MultiAgentOrchestrator:
    """LangGraph 1.2 Hybrid Orchestrator-Workers coordinating 5 specialized agents + Critic."""

    supervisor_nhi: AgentNHI = "nhi:supervisor"

    def __init__(
        self,
        *,
        preferences=None,
        catalog=None,
        saved_offers=None,
        kill_switch: KillSwitchRegistry | None = None,
        audit_hook=None,
        telemetry: GenAITelemetry | None = None,
        inter_agent_signing_key: bytes | None = None,
    ):
        self.kill_switch = kill_switch or KillSwitchRegistry()
        self.telemetry = telemetry or GenAITelemetry()
        self._signing_key = inter_agent_signing_key or secrets.token_bytes(32)
        self.critic = GuardrailCritic(
            kill_switch=self.kill_switch,
            audit_hook=audit_hook,
            signing_key=self._signing_key,
        )
        self.preference = PreferenceSpecialistAgent(preferences)
        self.research = ResearchGeoAgent(catalog)
        self.intake = QuarantinedIntakeAgent()
        self.decision = DecisionAdvisorAgent(saved_offers)
        self._session_steps: dict[str, int] = {}
        self.graph = self._build_graph()

    def _sign(self, res: SpecialistResult) -> SpecialistResult:
        return sign_specialist_result(res, self._signing_key)

    def _build_graph(self):
        builder = StateGraph(HomeMatchGraphState)

        def supervisor_node(state: HomeMatchGraphState) -> dict[str, Any]:
            with self.telemetry.span(
                "agent.supervisor.route",
                operation="invoke_agent",
                agent_name="supervisor",
                agent_nhi=self.supervisor_nhi,
            ) as sp:
                routes = classify_routes(state)
                sp.set_attribute("homematch.routes", ",".join(routes))
            return {
                "routes": routes,
                "agent_stages": [
                    {"agent": "supervisor", "nhi": self.supervisor_nhi, "routes": routes}
                ],
            }

        def fan_out(state: HomeMatchGraphState) -> list[Send]:
            sends: list[Send] = []
            max_steps = max(1, int(self.kill_switch.max_steps_per_session))
            for target in (state.get("routes") or [])[:max_steps]:
                ok, reason = self.kill_switch.is_allowed(target)
                if not ok:
                    sends.append(
                        Send(
                            "blocked_node",
                            {"blocked_agent": target, "reason": reason or "DISABLED"},
                        )
                    )
                    continue
                sends.append(Send(f"{target}_node", state))
            return sends

        def blocked_node(payload: dict[str, Any]) -> dict[str, Any]:
            agent = payload["blocked_agent"]
            nhi_map: dict[str, AgentNHI] = {
                "preference": "nhi:pref-agent",
                "research": "nhi:research-agent",
                "intake": "nhi:intake-agent",
                "decision": "nhi:decision-agent",
            }
            return {
                "specialist_results": [
                    self._sign(
                        SpecialistResult(
                            agent=agent,
                            nhi=nhi_map.get(agent, "nhi:supervisor"),
                            status="BLOCKED",
                            provenance="deterministic_tool",
                            summary=f"Tác tử {agent} đang tạm dừng ({payload['reason']}).",
                        )
                    )
                ]
            }

        def preference_node(state: HomeMatchGraphState) -> dict[str, Any]:
            with self.telemetry.span(
                "agent.preference.run",
                operation="invoke_agent",
                agent_name="preference",
                agent_nhi=self.preference.nhi,
                conversation_id=state.get("search_id"),
            ):
                try:
                    res = self.preference.run(
                        owner_id=state["owner_id"],
                        search_id=state["search_id"],
                        user_message=state["user_message"],
                    )
                except Exception as exc:  # noqa: BLE001 - isolate subagent failure (MAST FM-2.1)
                    res = SpecialistResult(
                        agent="preference",
                        nhi=self.preference.nhi,
                        status="BLOCKED",
                        provenance="deterministic_tool",
                        summary=f"Tác tử hồ sơ tạm gián đoạn ({type(exc).__name__}); phiên vẫn được giữ nguyên.",
                    )
            return {"specialist_results": [self._sign(res)]}

        def research_node(state: HomeMatchGraphState) -> dict[str, Any]:
            with self.telemetry.span(
                "agent.research.run",
                operation="invoke_agent",
                agent_name="research",
                agent_nhi=self.research.nhi,
                conversation_id=state.get("search_id"),
            ):
                try:
                    area_match = _AREA_HINT_RE.search(state.get("user_message") or "")
                    hint = area_match.group(1).strip(" .,?!") if area_match else None
                    res = self.research.run(
                        owner_id=state["owner_id"],
                        search_id=state["search_id"],
                        user_message=state["user_message"],
                        area_hint=hint,
                    )
                except Exception as exc:  # noqa: BLE001 - isolate subagent failure (MAST FM-2.1)
                    res = SpecialistResult(
                        agent="research",
                        nhi=self.research.nhi,
                        status="BLOCKED",
                        provenance="deterministic_tool",
                        summary=f"Tác tử tìm kiếm tạm gián đoạn ({type(exc).__name__}); không bịa phòng thay thế.",
                    )
            return {"specialist_results": [self._sign(res)]}

        def intake_node(state: HomeMatchGraphState) -> dict[str, Any]:
            with self.telemetry.span(
                "agent.intake.run",
                operation="invoke_agent",
                agent_name="intake",
                agent_nhi=self.intake.nhi,
                conversation_id=state.get("search_id"),
            ):
                try:
                    res = self.intake.run(
                        pasted_text=state.get("pasted_text"),
                        attached_listing=state.get("attached_listing_untrusted"),
                    )
                except Exception as exc:  # noqa: BLE001 - isolate subagent failure (MAST FM-2.1)
                    res = SpecialistResult(
                        agent="intake",
                        nhi=self.intake.nhi,
                        status="BLOCKED",
                        provenance="untrusted_external",
                        summary=f"Tác tử kiểm định bài dán tạm gián đoạn ({type(exc).__name__}); không ghi dữ liệu chưa kiểm chứng.",
                    )
            return {"specialist_results": [self._sign(res)]}

        def decision_node(state: HomeMatchGraphState) -> dict[str, Any]:
            with self.telemetry.span(
                "agent.decision.run",
                operation="invoke_agent",
                agent_name="decision",
                agent_nhi=self.decision.nhi,
                conversation_id=state.get("search_id"),
            ):
                try:
                    res = self.decision.run(
                        owner_id=state["owner_id"],
                        search_id=state["search_id"],
                        user_message=state["user_message"],
                    )
                except Exception as exc:  # noqa: BLE001 - isolate subagent failure (MAST FM-2.1)
                    res = SpecialistResult(
                        agent="decision",
                        nhi=self.decision.nhi,
                        status="BLOCKED",
                        provenance="deterministic_tool",
                        summary=f"Tác tử phân tích F04 tạm gián đoạn ({type(exc).__name__}); vui lòng xem bảng F04 trực tiếp.",
                    )
            return {"specialist_results": [self._sign(res)]}

        def synthesize_node(state: HomeMatchGraphState) -> dict[str, Any]:
            results = state.get("specialist_results", [])
            input_req = next(
                (
                    {
                        "agent": r.agent,
                        "prompt": r.input_required_prompt,
                        "options": r.input_required_options,
                    }
                    for r in results
                    if r.status == "INPUT_REQUIRED"
                ),
                None,
            )
            parts = [r.summary for r in results if r.summary]
            draft = " ".join(parts) or "Mình đã tiếp nhận yêu cầu của bạn."
            stages = list(state.get("agent_stages", []))
            for r in results:
                stages.append(
                    {
                        "agent": r.agent,
                        "nhi": r.nhi,
                        "status": r.status,
                        "provenance": r.provenance,
                    }
                )
            return {
                "draft_reply": draft,
                "agent_stages": stages,
                "input_required": input_req,
            }

        def critic_node(state: HomeMatchGraphState) -> dict[str, Any]:
            with self.telemetry.span(
                "agent.guardrail_critic.audit",
                operation="guardrail_audit",
                agent_name="guardrail_critic",
                agent_nhi=self.critic.nhi,
            ) as sp:
                _, inj_flags = self.critic.scan_untrusted_inputs(
                    pasted_text=state.get("pasted_text"),
                    attached_listing=state.get("attached_listing_untrusted"),
                )
                verdict = self.critic.audit_output(
                    draft_reply=state.get("draft_reply", ""),
                    specialist_results=state.get("specialist_results", []),
                    untrusted_injection_flags=inj_flags,
                )
                sp.set_attribute("homematch.guardrail.blocked", not verdict.allowed)
                sp.set_attribute("homematch.guardrail.injection", verdict.injection_detected)
                sp.set_attribute(
                    "homematch.guardrail.numeric_mismatch", verdict.numeric_mismatch_found
                )
            final = verdict.corrected_reply or state.get("draft_reply", "")
            stages = [
                *state.get("agent_stages", []),
                {
                    "agent": "guardrail_critic",
                    "nhi": self.critic.nhi,
                    "allowed": verdict.allowed,
                    "injection_detected": verdict.injection_detected,
                    "numeric_mismatch_found": verdict.numeric_mismatch_found,
                },
            ]
            return {
                "guardrail": verdict,
                "final_reply": final,
                "agent_stages": stages,
            }

        builder.add_node("supervisor", supervisor_node)
        builder.add_node("blocked_node", blocked_node)
        builder.add_node("preference_node", preference_node)
        builder.add_node("research_node", research_node)
        builder.add_node("intake_node", intake_node)
        builder.add_node("decision_node", decision_node)
        builder.add_node("synthesize", synthesize_node)
        builder.add_node("guardrail_critic", critic_node)

        builder.add_edge(START, "supervisor")
        builder.add_conditional_edges(
            "supervisor",
            fan_out,
            ["blocked_node", "preference_node", "research_node", "intake_node", "decision_node"],
        )
        for leaf in (
            "blocked_node",
            "preference_node",
            "research_node",
            "intake_node",
            "decision_node",
        ):
            builder.add_edge(leaf, "synthesize")
        builder.add_edge("synthesize", "guardrail_critic")
        builder.add_edge("guardrail_critic", END)
        return builder.compile()

    async def ainvoke(
        self,
        *,
        owner_id: str,
        search_id: str,
        user_message: str,
        pasted_text: str | None = None,
        attached_listing_untrusted: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Enforce hard per-session step budget from KillSwitchRegistry (FM-1.3 / ASI02 / ASI08).
        session_key = f"{owner_id}:{search_id}"
        used = self._session_steps.get(session_key, 0)
        if used >= self.kill_switch.max_steps_per_session:
            return {
                "routes": [],
                "reply": (
                    "Đã chạm giới hạn số lượt điều phối an toàn trong phiên này. "
                    "Vui lòng mở đợt tìm mới hoặc dùng trực tiếp bảng F03/F04."
                ),
                "agent_stages": [
                    {
                        "agent": "supervisor",
                        "nhi": self.supervisor_nhi,
                        "status": "BUDGET_EXHAUSTED",
                    }
                ],
                "guardrail": {
                    "allowed": False,
                    "blocked_reason": "MAX_SESSION_STEPS_EXCEEDED",
                    "injection_detected": False,
                    "numeric_mismatch_found": False,
                    "unmatched_numbers": [],
                    "corrected_reply": None,
                },
                "input_required": None,
                "specialists": [],
            }
        self._session_steps[session_key] = used + 1

        initial: HomeMatchGraphState = {
            "owner_id": owner_id,
            "search_id": search_id,
            "user_message": user_message,
            "pasted_text": pasted_text,
            "attached_listing_untrusted": attached_listing_untrusted,
            "specialist_results": [],
        }
        with self.telemetry.workflow_span("homematch_orchestrator", conversation_id=search_id):
            result = await self.graph.ainvoke(initial)
        return {
            "routes": result.get("routes", []),
            "reply": result.get("final_reply", ""),
            "agent_stages": result.get("agent_stages", []),
            "guardrail": result["guardrail"].model_dump() if result.get("guardrail") else None,
            "input_required": result.get("input_required"),
            "specialists": [r.model_dump() for r in result.get("specialist_results", [])],
        }
