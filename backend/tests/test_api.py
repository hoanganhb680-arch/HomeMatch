from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.auth import seed
from app.db import Base, Message, Run, Thread
from app.main import create_app
from app.settings import Settings


@pytest.fixture
def clients(tmp_path):
    app = create_app(
        Settings(
            database_url=f"sqlite:///{tmp_path / 'api.sqlite'}",
            model_mode="fixture",
            secure_cookie=False,
        )
    )
    sessions = app.state.sessions
    engine = sessions.kw["bind"]
    Base.metadata.create_all(engine)
    seed(sessions, "test-password")
    alice, bob = TestClient(app), TestClient(app)
    try:
        for client, account in [(alice, "an"), (bob, "binh")]:
            response = client.post(
                "/v1/auth/login", json={"account": account, "password": "test-password"}
            )
            assert response.status_code == 200, response.text
        yield alice, bob, engine
    finally:
        alice.close()
        bob.close()
        engine.dispose()


def create_conversation(client, title, **kwargs):
    response = client.post("/v1/conversations", json={"title": title, **kwargs})
    assert response.status_code == 201, response.text
    return response.json()


def patch_profile(client, search, current, persistent, scope, *operations, notes=()):
    response = client.patch(
        "/v1/preferences",
        params={"search_id": search},
        json={
            "operation_id": str(uuid4()),
            "expected_versions": {"persistent": persistent, "current_search": current},
            "scope": scope,
            "operations": list(operations),
            "unresolved_notes": [{"text": note} for note in notes],
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "SUCCESS"
    return response.json()["operation_id"]


def revision_id(client, search, operation_id):
    response = client.get("/v1/preferences/revisions", params={"search_id": search})
    assert response.status_code == 200, response.text
    return next(
        row["id"] for row in response.json()["revisions"] if row["operation_id"] == operation_id
    )


def preview(client, search, revision):
    return client.get(
        f"/v1/preferences/revisions/{revision}/restore-preview", params={"search_id": search}
    )


def restore(client, search, revision, versions):
    return client.post(
        "/v1/preferences:restore",
        params={"search_id": search},
        json={
            "revision_id": revision,
            "operation_id": str(uuid4()),
            "expected_versions": versions,
        },
    )


def test_conversations_return_the_shared_search_metadata(clients):
    alice, bob, engine = clients
    first = create_conversation(alice, "Tìm nhà Quận 1")
    second = create_conversation(alice, "Phòng gần công viên", search_id=first["search_id"])
    third = create_conversation(alice, "Tìm nhà Quận 7")
    foreign = create_conversation(bob, "Đợt tìm riêng")
    assert first["search_title"] == second["search_title"] == "Tìm nhà Quận 1"
    assert first["search_created_at"] == second["search_created_at"]
    assert second["title"] == "Phòng gần công viên"

    selects = []

    def record_select(_conn, _cursor, statement, *_args):
        if "search_contexts" in statement.lower():
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", record_select)
    try:
        listing = alice.get("/v1/conversations").json()["conversations"]
    finally:
        event.remove(engine, "before_cursor_execute", record_select)
    assert listing == [third, second, first]
    assert len(selects) == 1

    detail = alice.get(f"/v1/conversations/{second['id']}").json()
    assert {key: detail[key] for key in second} == second
    assert detail["messages"] == []
    assert alice.get(f"/v1/conversations/{foreign['id']}").status_code == 403
    assert bob.post("/v1/conversations", json={"search_id": first["search_id"]}).status_code == 403


def test_conversation_can_use_a_distinct_title_for_the_new_search(clients):
    alice, _, _ = clients
    first = create_conversation(alice, "Trò chuyện đầu tiên", search_title="Lần tìm nhà")
    second = create_conversation(
        alice,
        "Trò chuyện tiếp theo",
        search_id=first["search_id"],
        search_title="Tên chỉ dùng khi tạo đợt tìm",
    )
    assert first["title"] == "Trò chuyện đầu tiên"
    assert second["title"] == "Trò chuyện tiếp theo"
    assert first["search_title"] == second["search_title"] == "Lần tìm nhà"
    assert first["search_created_at"] == second["search_created_at"]
    response = alice.post("/v1/conversations", json={"search_title": " "})
    assert response.status_code == 422


def test_restore_preview_shows_later_fields_and_notes_removed_by_the_full_restore(clients):
    alice, _, _ = clients
    search = create_conversation(alice, "Đợt tìm thứ nhất")["search_id"]
    original = patch_profile(
        alice,
        search,
        0,
        0,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.max", "value": 4_000_000},
    )
    revision = revision_id(alice, search, original)
    patch_profile(
        alice,
        search,
        1,
        0,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.target", "value": 3_000_000},
        notes=("Chung chủ nếu giờ giấc tự do",),
    )
    before = alice.get("/v1/preferences", params={"search_id": search}).json()

    response = preview(alice, search, revision)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope"] == "CURRENT_SEARCH"
    assert data["versions"] == {"persistent": 0, "current_search": 2}
    changes = {change["field"]: change for change in data["changes"]}
    assert set(changes) == {"budget.max", "budget.target", "unresolved_notes"}
    for field, value in [("budget.max", 4_000_000), ("budget.target", 3_000_000)]:
        assert changes[field]["old"]["value"] == value
        assert changes[field]["new"] is None
    assert changes["unresolved_notes"]["old"][0]["text"] == "Chung chủ nếu giờ giấc tự do"
    assert changes["unresolved_notes"]["new"] == []
    assert data["effective_changes"] == data["changes"]
    assert alice.get("/v1/preferences", params={"search_id": search}).json() == before

    saved = restore(alice, search, revision, data["versions"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["committed_changes"] == data["changes"]
    assert saved.json()["snapshot"]["profile"]["items"] == {}


def test_persistent_restore_preview_excludes_overrides_from_effective_diff(clients):
    alice, _, _ = clients
    source = create_conversation(alice, "Đợt tìm nguồn")["search_id"]
    target = create_conversation(alice, "Đợt tìm đang xem")["search_id"]
    original = patch_profile(
        alice,
        source,
        0,
        0,
        "PERSISTENT",
        {"op": "SET", "field": "budget.max", "value": 4_000_000},
        {"op": "SET", "field": "budget.target", "value": 3_000_000},
    )
    revision = revision_id(alice, source, original)
    patch_profile(
        alice,
        target,
        0,
        1,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.max", "value": 5_000_000},
    )

    response = preview(alice, target, revision)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope"] == "PERSISTENT"
    assert data["versions"] == {"persistent": 1, "current_search": 1}
    assert [change["field"] for change in data["changes"]] == ["budget.max", "budget.target"]
    assert data["effective_changes"] == [data["changes"][1]]


def test_restore_preview_requires_an_owned_search_and_revision(clients):
    alice, bob, _ = clients
    source = create_conversation(alice, "Đợt tìm nguồn")["search_id"]
    other = create_conversation(alice, "Đợt tìm khác")["search_id"]
    foreign = create_conversation(bob, "Đợt tìm riêng")["search_id"]
    original = patch_profile(
        alice,
        source,
        0,
        0,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.max", "value": 4_000_000},
    )
    revision = revision_id(alice, source, original)

    assert preview(alice, other, revision).status_code == 403
    assert preview(bob, foreign, revision).status_code == 403
    assert preview(bob, source, revision).status_code == 403
    assert preview(alice, source, str(uuid4())).status_code == 403
    with TestClient(alice.app) as anonymous:
        assert preview(anonymous, source, revision).status_code == 401


def test_restore_rejects_a_race_after_the_preview(clients):
    alice, _, _ = clients
    search = create_conversation(alice, "Đợt tìm đang xem")["search_id"]
    original = patch_profile(
        alice,
        search,
        0,
        0,
        "CURRENT_SEARCH",
        {"op": "SET", "field": "budget.max", "value": 4_000_000},
    )
    revision = revision_id(alice, search, original)
    response = preview(alice, search, revision)
    assert response.status_code == 200, response.text
    patch_profile(
        alice,
        search,
        1,
        0,
        "PERSISTENT",
        {"op": "SET", "field": "budget.max", "value": 6_000_000},
    )
    stale = restore(alice, search, revision, response.json()["versions"])
    assert stale.status_code == 409, stale.text
    assert stale.json()["versions"] == {"persistent": 1, "current_search": 1}
    assert stale.json()["snapshot"]["profile"]["items"]["budget.max"]["value"] == 4_000_000


def test_conversation_history_searches_owned_message_text(clients):
    alice, bob, engine = clients
    first = create_conversation(alice, "Cuộc trò chuyện mới")
    foreign = create_conversation(bob, "Chat riêng")
    with Session(engine) as db:
        for thread, message in [
            (first, "Căn hộ 100% sáng    gần trường " + "x" * 100),
            (foreign, "Căn hộ riêng gần trường"),
        ]:
            row = db.get(Thread, thread["id"])
            run = Run(
                thread_id=row.id, owner_id=row.owner_id, request_id=str(uuid4()),
                fingerprint="fixture", deadline=0, status="COMPLETED",
            )
            db.add(run)
            db.flush()
            db.add(Message(thread_id=row.id, run_id=run.id, role="user", text=message))
        db.commit()

    items = alice.get("/v1/conversations", params={"q": "gần trường"}).json()["conversations"]
    assert [item["id"] for item in items] == [first["id"]]
    assert items[0]["preview"].startswith("Căn hộ 100% sáng gần trường")
    assert len(items[0]["preview"]) <= 72
    assert alice.get("/v1/conversations", params={"q": "% sáng"}).json()["conversations"] == items
    assert alice.get("/v1/conversations", params={"q": "riêng gần trường"}).json()["conversations"] == []
