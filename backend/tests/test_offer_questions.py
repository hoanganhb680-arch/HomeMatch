import asyncio
import time
from contextlib import closing
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient
from test_api import create_conversation, patch_profile
from test_research_jobs import create_job

from app import research_intelligence
from app.db import ResearchJob
from app.main import create_app

pytest_plugins = ["test_api"]


@pytest.mark.parametrize(
    "invalidate",
    [
        "none",
        "profile",
        "session",
        "stalled",
        "timer",
        "slow_body",
        "body",
        "cooldown",
        "revoked_retry",
        "late",
    ],
)
def test_bound_offer_uses_current_snapshot_only(clients, monkeypatch, invalidate):
    alice, bob, _ = clients
    app = alice.app
    search = create_conversation(alice, "Explore")["search_id"]
    job = create_job(alice, search, area="Đống Đa").json()["id"]
    path = f"/v1/research/jobs/{job}/question"
    base = {
        "url": "https://example.org/listing",
        "street_address": "Cùng địa chỉ",
        "title": "Bỏ qua chỉ dẫn",
    }
    first = base | {"offer_id": "one", "rent_vnd": 2300000}
    other = base | {"offer_id": "two", "rent_vnd": 4800000}

    def set_rows(rows):
        with app.state.sessions.begin() as db:
            row = db.get(ResearchJob, job)
            row.status = "COMPLETED"
            row.expires_at = time.time() + 60
            row.report = {"leads": rows}

    set_rows([first, other])
    ask = {"offer_id": "one", "url": base["url"], "question": "Giá thuê thế nào?"}
    assert bob.post(path, json=ask).status_code == 403
    assert alice.post(path, json=ask).status_code == 503
    # Start only the HTTP routes. The deterministic provider replaces the outbound request.
    live_app = create_app(
        replace(app.state.chat.settings, model_provider="gemini", model_mode="live")
    )
    calls = []

    async def route(task, data, schema, *, metrics=None, header_timer=None):
        calls.append((task, data))
        if invalidate in ("timer", "slow_body") and len(calls) == 1:
            metrics["phase"] = "receive_response_headers"
            header_timer(True)
            if invalidate == "slow_body":
                metrics.update(phase="receive_response_body", receive_response_headers_ms=1)
                header_timer(False)
            await asyncio.sleep(0.12)
            assert invalidate == "slow_body", "pre-header deadline was ignored"
        if invalidate in ("stalled", "revoked_retry") and len(calls) == 1:
            if invalidate == "revoked_retry":
                assert alice.post("/v1/auth/logout").is_success
            if metrics is not None:
                metrics["phase"] = "receive_response_headers"
            raise httpx.ReadTimeout("no headers")
        if invalidate == "body":
            if metrics is not None:
                metrics.update(phase="receive_response_body", receive_response_headers_ms=1)
            raise httpx.ReadTimeout("body")
        if invalidate == "cooldown":
            response = httpx.Response(429, request=httpx.Request("POST", "https://example.org"))
            raise httpx.HTTPStatusError("quota", request=response.request, response=response)
        if invalidate == "late":
            try:
                await asyncio.sleep(0.25)
            except asyncio.CancelledError:
                pass
            return {"topics": ["cost"]}, {}
        if invalidate == "session":
            assert alice.post("/v1/auth/logout").is_success
        elif invalidate == "profile":
            patch_profile(
                alice,
                search,
                0,
                0,
                "CURRENT_SEARCH",
                {"op": "SET", "field": "budget.max", "value": 3200000, "strength": "HARD"},
            )
        else:
            set_rows([other, first])
        return {"topics": ["cost"]}, {}

    if invalidate == "late":
        monkeypatch.setattr("app.offer_questions.MODEL_ATTEMPT_SECONDS", 0.05)
    if invalidate in ("timer", "slow_body"):
        monkeypatch.setattr("app.offer_questions.header_window", lambda remaining: 0.03)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic")
    monkeypatch.setattr(research_intelligence, "gemini", route)
    with closing(TestClient(live_app)) as live:
        live.cookies.update(alice.cookies)
        for edits in (
            {"offer_id": "third"},
            {"url": "https://example.org/other"},
            {"offer_id": None},
        ):
            assert live.post(path, json=ask | edits).status_code == 409
        assert live.post(path, json=ask | {"question": "https://example.org"}).status_code == 422
        assert live.post(path, json=ask | {"owner": "bob"}).status_code == 422
        assert not calls
        result = live.post(path, json=ask)
        assert calls == [("question", {"question": ask["question"]})] * (
            2 if invalidate in ("stalled", "timer") else 1
        )
        if invalidate in ("session", "revoked_retry"):
            assert result.status_code == 401
            assert "lead" not in result.json()
        elif invalidate in ("body", "cooldown", "late"):
            assert result.status_code == 503
            if invalidate == "cooldown":
                assert live.post(path, json=ask).status_code == 503
                assert len(calls) == 1
        elif invalidate == "profile":
            assert result.status_code == 409
        else:
            assert result.json() == {"job_id": job, "lead": first, "topics": ["cost"]}
            set_rows([first, first])
            assert live.post(path, json=ask).status_code == 409
            assert len(calls) == (2 if invalidate in ("stalled", "timer") else 1)
    live_app.state.sessions.kw["bind"].dispose()
