from uuid import uuid4

import pytest

from app.db import Account, Base, Search, build_engine, make_session_factory
from app.domain import Mutation
from app.preferences import PreferenceService


@pytest.fixture
def services(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path / 'test.sqlite'}")
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    with sessions.begin() as db:
        db.add_all(
            [
                Account(id="alice", password_hash="fixture"),
                Account(id="bob", password_hash="fixture"),
            ]
        )
        db.flush()
        db.add(Search(id="search", owner_id="alice"))
    yield PreferenceService(sessions), sessions
    engine.dispose()


def patch(*, key=None, versions=(0, 0), scope="CURRENT_SEARCH", value=4_000_000):
    return Mutation.model_validate(
        {
            "operation_id": key or str(uuid4()),
            "scope": scope,
            "expected_versions": dict(zip(("persistent", "current_search"), versions)),
            "operations": [
                {"op": "SET", "field": "budget.max", "value": value, "strength": "HARD"}
            ],
        }
    )


def test_receipt_replay_checks_ownership_and_payload(services):
    service, _ = services
    mutation = patch()
    receipt = service.update("alice", "search", mutation)
    assert receipt.status == "SUCCESS"
    assert receipt.versions == {"persistent": 0, "current_search": 1}
    assert service.update("alice", "search", mutation) == receipt
    assert service.update("bob", "search", mutation).status == "FORBIDDEN"
    changed = patch(key=str(mutation.operation_id), value=5_000_000)
    assert service.update("alice", "search", changed).status == "INVALID_INPUT"
    assert len(service.history("alice", "search")) == 1


def test_both_versions_and_conflict_snapshot(services):
    service, _ = services
    assert service.update("alice", "search", patch(scope="PERSISTENT")).status == "SUCCESS"
    stale = service.update("alice", "search", patch())
    assert stale.status == "VERSION_CONFLICT"
    assert stale.snapshot["versions"] == {"persistent": 1, "current_search": 0}
    assert stale.snapshot["profile"]["items"]["budget.max"]["value"] == 4_000_000
    assert service.update("alice", "search", patch(versions=(1, 0))).status == "SUCCESS"
    assert service.update("alice", "search", patch(versions=(1, 1))).status == "NO_CHANGE"
    assert service.read("alice", "search")["versions"] == {"persistent": 1, "current_search": 1}


def test_new_default_keeps_other_search_overrides_consistent(services):
    service, sessions = services
    with sessions.begin() as db:
        db.add(Search(id="other-search", owner_id="alice"))
    target = Mutation.model_validate(
        {
            "operation_id": str(uuid4()),
            "scope": "CURRENT_SEARCH",
            "expected_versions": {"persistent": 0, "current_search": 0},
            "operations": [{"op": "SET", "field": "budget.target", "value": 5_000_000}],
        }
    )
    assert service.update("alice", "other-search", target).status == "SUCCESS"
    rejected = service.update("alice", "search", patch(scope="PERSISTENT", value=4_000_000))
    assert rejected.status == "NEEDS_CLARIFICATION"
    assert service.read("alice", "other-search")["versions"]["persistent"] == 0
