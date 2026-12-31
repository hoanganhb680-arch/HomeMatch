"""OpenTelemetry GenAI v0.1.0 Semantic Conventions Telemetry & OTLP Exporter (Task 19 / P1-A).

Pinned to OpenTelemetry GenAI Semantic Conventions v0.1.0:
- `invoke_workflow {gen_ai.agent.name}` (outer orchestrator span)
- `invoke_agent {gen_ai.agent.name}` (each specialist agent with parent-child linkage)
- `execute_tool {gen_ai.tool.name}` (`gen_ai.tool.call.id`, `gen_ai.tool.type`, `gen_ai.conversation.id`)
- W3C `traceparent` propagation via MCP `params._meta["traceparent"]`
- Automatic secret & PII redaction (preserving `gen_ai.usage.*_tokens` counters)
- Bounded in-memory ring buffer + optional non-blocking OTLP/HTTP JSON export via `httpx`.
"""

from __future__ import annotations

import logging
import os
import re
import secrets
import time
from collections import Counter, deque
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

import httpx
from opentelemetry import trace

logger = logging.getLogger("homematch.telemetry")

OTEL_GENAI_SPEC_VERSION = "0.1.0"

_SENSITIVE_KEY_RE = re.compile(
    r"(api[_-]?key|secret|password|passwd|cookie|authorization|credential|"
    r"(?:access|refresh|auth|bearer|session|id)[_-]?token|^token$)",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_VN_PHONE_RE = re.compile(r"(?<!\d)(?:\+?84|0)(?:3|5|7|8|9)\d{8}(?!\d)")
_TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}$")

_CURRENT_TRACE_ID: ContextVar[str | None] = ContextVar("homematch_trace_id", default=None)
_CURRENT_SPAN_ID: ContextVar[str | None] = ContextVar("homematch_span_id", default=None)


def parse_traceparent(header: str | None) -> tuple[str, str] | None:
    """Parse W3C traceparent (`00-<32hex trace_id>-<16hex span_id>-<flags>`)."""
    if not header or not isinstance(header, str):
        return None
    m = _TRACEPARENT_RE.match(header.strip().lower())
    if not m:
        return None
    return m.group(1), m.group(2)


def format_traceparent(trace_id: str, span_id: str) -> str:
    return f"00-{trace_id}-{span_id}-01"


def current_traceparent() -> str | None:
    tid = _CURRENT_TRACE_ID.get()
    sid = _CURRENT_SPAN_ID.get()
    if tid and sid:
        return format_traceparent(tid, sid)
    return None


def _redact_string(val: str) -> str:
    val = _EMAIL_RE.sub("[EMAIL_REDACTED]", val)
    val = _VN_PHONE_RE.sub("[PHONE_REDACTED]", val)
    return val[:500]


def redact_span_attributes(attrs: dict[str, Any]) -> dict[str, Any]:
    """Strip secrets, bearer tokens, emails, and Vietnamese phone numbers from span attributes."""
    cleaned: dict[str, Any] = {}
    for k, v in attrs.items():
        if _SENSITIVE_KEY_RE.search(k):
            cleaned[k] = "[REDACTED]"
            continue
        if isinstance(v, str):
            cleaned[k] = _redact_string(v)
        elif isinstance(v, (int, float, bool)) or v is None:
            cleaned[k] = v
        else:
            cleaned[k] = _redact_string(str(v))
    return cleaned


@dataclass
class SpanRecorder:
    name: str
    trace_id: str
    span_id: str
    parent_span_id: str | None
    start_ns: int
    attributes: dict[str, Any] = field(default_factory=dict)
    end_ns: int = 0
    status_code: str = "OK"
    error_type: str | None = None

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def set_usage(
        self,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cache_read_tokens: int = 0,
    ) -> None:
        self.attributes["gen_ai.usage.input_tokens"] = max(0, int(input_tokens))
        self.attributes["gen_ai.usage.output_tokens"] = max(0, int(output_tokens))
        self.attributes["gen_ai.usage.cache_read_tokens"] = max(0, int(cache_read_tokens))

    def finish(self, *, error: Exception | None = None) -> dict[str, Any]:
        self.end_ns = time.time_ns()
        latency_ms = round((self.end_ns - self.start_ns) / 1_000_000, 3)
        self.attributes["homematch.latency_ms"] = latency_ms
        if error is not None:
            self.status_code = "ERROR"
            self.error_type = type(error).__name__
            self.attributes["error.type"] = self.error_type
        return {
            "name": self.name,
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "start_time_unix_nano": self.start_ns,
            "end_time_unix_nano": self.end_ns,
            "latency_ms": latency_ms,
            "status": self.status_code,
            "attributes": redact_span_attributes(self.attributes),
        }


class GenAITelemetry:
    """OpenTelemetry GenAI v0.1.0 span tracker + MCP traceparent propagation + OTLP exporter."""

    spec_version = OTEL_GENAI_SPEC_VERSION

    def __init__(
        self,
        *,
        service_name: str = "homematch-backend",
        max_spans: int = 500,
        otlp_endpoint: str | None = None,
    ):
        self.service_name = service_name
        self.otlp_endpoint = (
            otlp_endpoint
            if otlp_endpoint is not None
            else (os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or "").strip() or None
        )
        self._spans: deque[dict[str, Any]] = deque(maxlen=max(10, int(max_spans)))
        self._otel_tracer = trace.get_tracer("homematch.genai", OTEL_GENAI_SPEC_VERSION)

    @contextmanager
    def span(
        self,
        name: str,
        *,
        operation: str = "invoke_agent",
        system: str = "homematch",
        agent_name: str | None = None,
        agent_nhi: str | None = None,
        conversation_id: str | None = None,
        tool_name: str | None = None,
        tool_call_id: str | None = None,
        tool_type: str | None = None,
        model: str | None = None,
        parent_traceparent: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Iterator[SpanRecorder]:
        parsed_parent = parse_traceparent(parent_traceparent)
        if parsed_parent is not None:
            trace_id, parent_span_id = parsed_parent
        else:
            trace_id = _CURRENT_TRACE_ID.get() or secrets.token_hex(16)
            parent_span_id = _CURRENT_SPAN_ID.get()
        span_id = secrets.token_hex(8)

        base_attrs: dict[str, Any] = {
            "gen_ai.system": system,
            "gen_ai.operation.name": operation,
            "gen_ai.semconv.version": OTEL_GENAI_SPEC_VERSION,
        }
        if agent_name:
            base_attrs["gen_ai.agent.name"] = agent_name
        if agent_nhi:
            base_attrs["gen_ai.agent.nhi"] = agent_nhi
        if conversation_id:
            base_attrs["gen_ai.conversation.id"] = conversation_id
        if tool_name:
            base_attrs["gen_ai.tool.name"] = tool_name
            base_attrs["gen_ai.tool.call.id"] = tool_call_id or secrets.token_hex(8)
            base_attrs["gen_ai.tool.type"] = tool_type or "function"
        if model:
            base_attrs["gen_ai.request.model"] = model
        if attributes:
            base_attrs.update(attributes)

        rec = SpanRecorder(
            name=name,
            trace_id=trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            start_ns=time.time_ns(),
            attributes=base_attrs,
        )
        tok_tid = _CURRENT_TRACE_ID.set(trace_id)
        tok_sid = _CURRENT_SPAN_ID.set(span_id)
        err_caught: Exception | None = None
        with self._otel_tracer.start_as_current_span(name) as otel_span:
            try:
                yield rec
            except Exception as exc:
                err_caught = exc
                raise
            finally:
                _CURRENT_TRACE_ID.reset(tok_tid)
                _CURRENT_SPAN_ID.reset(tok_sid)
                finished = rec.finish(error=err_caught)
                for k, v in finished["attributes"].items():
                    if isinstance(v, (str, int, float, bool)):
                        otel_span.set_attribute(k, v)
                self._spans.append(finished)

    @contextmanager
    def workflow_span(
        self,
        workflow_name: str,
        *,
        conversation_id: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Iterator[SpanRecorder]:
        with self.span(
            f"invoke_workflow {workflow_name}",
            operation="invoke_workflow",
            agent_name=workflow_name,
            conversation_id=conversation_id,
            attributes=attributes,
        ) as rec:
            yield rec

    @contextmanager
    def tool_span(
        self,
        tool_name: str,
        *,
        agent_name: str | None = None,
        conversation_id: str | None = None,
        tool_call_id: str | None = None,
        tool_type: str = "mcp_tool",
        parent_traceparent: str | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Iterator[SpanRecorder]:
        with self.span(
            f"execute_tool {tool_name}",
            operation="execute_tool",
            agent_name=agent_name,
            conversation_id=conversation_id,
            tool_name=tool_name,
            tool_call_id=tool_call_id,
            tool_type=tool_type,
            parent_traceparent=parent_traceparent,
            attributes=attributes,
        ) as rec:
            yield rec

    def recent_spans(self, limit: int = 100) -> list[dict[str, Any]]:
        items = list(self._spans)
        return items[-max(1, limit) :]

    @staticmethod
    def _otlp_attr(key: str, value: Any) -> dict[str, Any]:
        if isinstance(value, bool):
            return {"key": key, "value": {"boolValue": value}}
        if isinstance(value, int):
            return {"key": key, "value": {"intValue": str(value)}}
        if isinstance(value, float):
            return {"key": key, "value": {"doubleValue": value}}
        return {"key": key, "value": {"stringValue": str(value)}}

    def to_otlp_json(self, spans: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Serialize spans into standard OTLP/HTTP ExportTraceServiceRequest JSON."""
        selected = spans if spans is not None else list(self._spans)
        otlp_spans = []
        for sp in selected:
            entry: dict[str, Any] = {
                "traceId": sp["trace_id"],
                "spanId": sp["span_id"],
                "name": sp["name"],
                "kind": 1,
                "startTimeUnixNano": str(sp["start_time_unix_nano"]),
                "endTimeUnixNano": str(sp["end_time_unix_nano"]),
                "attributes": [
                    self._otlp_attr(k, v) for k, v in (sp.get("attributes") or {}).items()
                ],
                "status": {"code": 2 if sp.get("status") == "ERROR" else 1},
            }
            if sp.get("parent_span_id"):
                entry["parentSpanId"] = sp["parent_span_id"]
            otlp_spans.append(entry)
        return {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            self._otlp_attr("service.name", self.service_name),
                            self._otlp_attr("service.version", "2.0.0"),
                            self._otlp_attr("gen_ai.semconv.version", OTEL_GENAI_SPEC_VERSION),
                        ]
                    },
                    "scopeSpans": [
                        {
                            "scope": {
                                "name": "homematch.genai",
                                "version": OTEL_GENAI_SPEC_VERSION,
                            },
                            "spans": otlp_spans,
                        }
                    ],
                }
            ]
        }

    async def flush_otlp(self, *, client: httpx.AsyncClient | None = None) -> bool:
        """Best-effort async OTLP/HTTP JSON export when `OTEL_EXPORTER_OTLP_ENDPOINT` is set."""
        if not self.otlp_endpoint or not self._spans:
            return False
        payload = self.to_otlp_json()
        try:
            if client is not None:
                resp = await client.post(self.otlp_endpoint, json=payload, timeout=3.0)
            else:
                async with httpx.AsyncClient(timeout=3.0, follow_redirects=False) as http:
                    resp = await http.post(self.otlp_endpoint, json=payload)
            return 200 <= resp.status_code < 300
        except Exception as exc:  # noqa: BLE001 - fail-open observability
            logger.debug("otlp_export_failed err=%s", type(exc).__name__)
            return False

    def summary(self) -> dict[str, Any]:
        spans = list(self._spans)
        latencies = sorted(float(s["latency_ms"]) for s in spans)
        by_agent: Counter[str] = Counter()
        total_in = 0
        total_out = 0
        total_cache = 0
        errors = 0
        guardrail_blocks = 0

        for sp in spans:
            attrs = sp.get("attributes") or {}
            agent = attrs.get("gen_ai.agent.name")
            if agent:
                by_agent[str(agent)] += 1
            total_in += int(attrs.get("gen_ai.usage.input_tokens") or 0)
            total_out += int(attrs.get("gen_ai.usage.output_tokens") or 0)
            total_cache += int(attrs.get("gen_ai.usage.cache_read_tokens") or 0)
            if sp.get("status") == "ERROR":
                errors += 1
            if attrs.get("homematch.guardrail.blocked"):
                guardrail_blocks += 1

        def _pct(p: float) -> float:
            if not latencies:
                return 0.0
            idx = min(len(latencies) - 1, max(0, round((len(latencies) - 1) * p)))
            return round(latencies[idx], 3)

        return {
            "service_name": self.service_name,
            "otel_genai_spec_version": OTEL_GENAI_SPEC_VERSION,
            "otlp_configured": bool(self.otlp_endpoint),
            "total_spans": len(spans),
            "error_spans": errors,
            "guardrail_blocks": guardrail_blocks,
            "latency_p50_ms": _pct(0.50),
            "latency_p95_ms": _pct(0.95),
            "total_input_tokens": total_in,
            "total_output_tokens": total_out,
            "total_cache_read_tokens": total_cache,
            "cache_hit_ratio": round(total_cache / max(1, total_in), 4) if total_in > 0 else 0.0,
            "by_agent": dict(by_agent),
        }
