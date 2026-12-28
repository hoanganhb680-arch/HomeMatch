"""Black box ASGI contract. Proposals supplied by the test, no grammar-based intent mocks."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from prototype import server

BASE = "http://127.0.0.1:13055"


def client():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=server.app),
        base_url=BASE,
        headers={"Origin": BASE},
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["explain", "compare"])
@pytest.mark.parametrize("reverse", [True, False])
async def test_all_target_ids_and_adjustments_survive_plan_projection(
    monkeypatch, action, reverse
):
    ids = list(server.ROOMS)[:3]
    if reverse:
        ids.reverse()

    async def model(q):
        return server.Proposal(action=action, targets=ids, question="")

    monkeypatch.setattr(server, "propose", model)
    async with client() as c:
        await c.get("/catalog")
        payload = {
            "request": str(uuid4()),
            "text": "arbitrary",
            "surface": "assistant",
            "selected": ids,
            "adjustments": {ids[0]: {"parking": 223451, "fees": 0, "utilities": None}},
        }
        data = (await c.post("/plan", json=payload)).json()
        assert data["ids"] == ids and data["action"] == "compare"
        assert set(data["costs"]) == set(ids)
        assert data["costs"][ids[0]] == {
            "floor": server.ROOMS[ids[0]]["rent"] + 223451,
            "missing": ["utilities"],
        }
        assert "parking" in data["differences"]


@pytest.mark.asyncio
async def test_double_submit_new_intent_two_sessions_and_scope(monkeypatch):
    calls = []

    async def model(q):
        calls.append(q.request)
        await asyncio.sleep(0.01)
        return server.Proposal(action="find", targets=[], question="")

    monkeypatch.setattr(server, "propose", model)
    payload = {"request": str(uuid4()), "text": "arbitrary", "surface": "explore"}
    async with client() as alice, client() as bob:
        assert (await alice.post("/plan", json=payload)).status_code == 403
        await alice.get("/catalog")
        await bob.get("/catalog")
        denied = await alice.post(
            "/plan", json=payload, headers={"Origin": "https://example.org"}
        )
        assert denied.status_code == 403
        jobs = await asyncio.gather(
            *(alice.post("/plan", json=payload) for _ in range(10))
        )
        assert all(r.status_code == 200 and r.json() == jobs[0].json() for r in jobs)
        assert len(calls) == 1
        changed = await alice.post("/plan", json=payload | {"text": "new payload"})
        assert changed.status_code == 409
        assert (await bob.post("/plan", json=payload)).status_code == 200
        assert (
            await alice.post("/plan", json=payload | {"request": str(uuid4())})
        ).is_success
        assert len(calls) == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [TimeoutError(), ValueError("bad json"), httpx.ConnectError("offline")]
)
async def test_unavailable_no_retry_storm(monkeypatch, error):
    hits = []

    async def model(q):
        hits.append(q.request)
        raise error

    monkeypatch.setattr(server, "propose", model)
    async with client() as c:
        await c.get("/catalog")
        q = {"request": str(uuid4()), "text": "arbitrary", "surface": "explore"}
        for _ in range(3):
            res = await c.post("/plan", json=q)
            assert res.status_code == 503 and res.json() == {"detail": "unavailable"}
        assert len(hits) == 1
