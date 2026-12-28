from fastapi.testclient import TestClient
from test_api import create_conversation

pytest_plugins = ["test_api"]

REGISTRATION = {"account": "new-tenant", "password": "long test phrase for this account"}


def test_ownership_registration_recovery_and_revocation(clients):
    alice, bob, _ = clients
    first, second, anonymous = (TestClient(alice.app) for _ in range(3))
    url = "/v1/auth/"
    guest = first.post(url + "guest").json()
    assert guest["guest"]
    assert first.patch("/v1/privacy", json={"memory_enabled": True}).status_code == 403
    assert first.get("/v1/privacy").json()["memory_enabled"] is False
    assert first.post(url + "guest").status_code == 409
    thread = create_conversation(first, "My first search")
    path = "/v1/conversations/" + thread["id"]
    assert second.post(url + "guest").json()["account"] != guest["account"]
    assert second.get(path).status_code in (403, 404)
    assert alice.post(url + "register", json=REGISTRATION).status_code == 403
    result = first.post(url + "register", json=REGISTRATION)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    code = result.json()["recovery_code"]
    assert result.json()["session"]["account"] == guest["account"]
    assert second.post(url + "register", json=REGISTRATION).status_code == 409
    assert second.get(url + "session").json()["guest"]
    assert first.get(path).is_success
    assert second.post(url + "login", json=REGISTRATION).is_success
    devices = first.get(url + "sessions").json()["sessions"]
    assert len(devices) == 2
    (other,) = [d for d in devices if not d["current"]]
    assert bob.delete(url + "sessions/" + other["id"]).is_success
    assert second.get(path).is_success
    assert first.delete(url + "sessions/" + other["id"]).is_success
    assert second.get(path).status_code == 401
    assert second.post(url + "login", json=REGISTRATION).is_success
    assert second.post(url + "recovery-code", json={"password": "wrong"}).status_code == 403
    fresh = first.post(url + "recovery-code", json={"password": REGISTRATION["password"]}).json()
    changed = REGISTRATION | {"password": "a replacement test password"}
    assert anonymous.post(url + "recover", json=changed | {"code": code}).status_code == 400
    assert first.get(path).is_success
    reset = changed | {"code": fresh["recovery_code"]}
    assert anonymous.post(url + "recover", json=reset).is_success
    assert anonymous.post(url + "recover", json=reset).status_code == 400
    assert first.get(path).status_code == second.get(path).status_code == 401
    assert first.post(url + "login", json=REGISTRATION).status_code == 401
    assert first.post(url + "login", json=changed).is_success
    assert first.get(path).is_success
    assert (
        first.post(url + "login", json=changed | {"account": guest["account"]}).status_code == 401
    )


def test_closed_demo_does_not_allow_guest_creation(clients):
    from dataclasses import replace

    from app.main import create_app

    demo = create_app(replace(clients[0].app.state.chat.settings, demo_username="private"))
    assert TestClient(demo).post("/v1/auth/guest").status_code == 403
