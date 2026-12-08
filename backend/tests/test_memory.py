import asyncio
import os
import subprocess
import sys
from time import monotonic
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.auth import seed
from app.db import Base, Outbox, Privacy, Search, Thread, build_engine, make_session_factory
from app.memory import MemoryConflict, MemoryService
from app.settings import Settings


class Provider:
    def __init__(self):
        self.sent = []
        self.deleted = []
        self.tasks = {}

    def create_user(self, key):
        return "zep-user"

    def create_thread(self, user, key):
        return "zep-thread"

    def ingest(self, thread, messages, key):
        self.sent.append(messages)
        return "ingestion"

    def delete(self, user, key):
        self.deleted.append(user)
        return "deletion"

    def task(self, task_id):
        return self.tasks.get(task_id, "pending")

    def search(self, user, query, timeout):
        return ["Từng thuê gần trường."]


@pytest.fixture
def store(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path / 'memory.sqlite'}")
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    seed(sessions, "tests")
    with sessions.begin() as db:
        db.add(Search(id="search", owner_id="an"))
        db.flush()
        db.add(Thread(id="thread", owner_id="an", search_id="search"))
    provider = Provider()
    memory = MemoryService(sessions, engine, Settings(), provider=provider, poll_interval=0)
    yield memory, provider, sessions
    engine.dispose()


def enqueue(memory, sessions, accepted_revision=None):
    with sessions.begin() as db:
        memory.enqueue_turn(
            db,
            "an",
            "thread",
            SimpleNamespace(id="message", text="Gần trường."),
            None,
            accepted_revision=accepted_revision
            if accepted_revision is not None
            else db.get(Privacy, "an").consent_revision,
        )


def test_off_revokes_queued_dispatch_and_retrieval(store):
    memory, provider, sessions = store
    enqueue(memory, sessions)
    assert memory.step() is False
    memory.set_enabled("an", True)
    enqueue(memory, sessions)
    memory.set_enabled("an", False)
    memory.step()
    assert not provider.sent
    memory.set_enabled("an", True)
    memory.step()
    assert not provider.sent


def test_delete_drains_accepted_ingestion_before_polling_delete(store):
    memory, provider, sessions = store
    memory.set_enabled("an", True)
    enqueue(memory, sessions)
    assert memory.step()
    assert len(provider.sent) == 1
    result = memory.delete("an")
    assert result["status"] == "WAITING"
    with pytest.raises(MemoryConflict):
        memory.set_enabled("an", True)
    memory.step()
    assert provider.deleted == []
    provider.tasks["ingestion"] = "succeeded"
    memory.step()
    memory.step()
    assert provider.deleted == ["zep-user"]
    assert memory.status("an")["deletion"]["status"] == "DELETING"
    provider.tasks["deletion"] = "succeeded"
    memory.step()
    assert memory.status("an")["deletion"]["status"] == "COMPLETED"
    memory.set_enabled("an", True)
    memory.step()
    assert len(provider.sent) == 1


def test_interrupted_submission_is_not_reported_deleted(store):
    memory, provider, sessions = store
    memory.set_enabled("an", True)
    enqueue(memory, sessions)
    with sessions.begin() as db:
        db.get(Outbox, 1).state = "DISPATCHING"
    memory.delete("an")
    memory.step()
    assert memory.status("an")["deletion"]["status"] == "NEEDS_RECONCILIATION"
    assert not provider.sent and not provider.deleted


def test_turn_accepted_before_consent_change_cannot_enqueue_after_reenable(store):
    memory, provider, sessions = store
    memory.set_enabled("an", True)
    with sessions() as db:
        accepted = db.get(Privacy, "an").consent_revision
    assert memory.delete("an")["status"] == "COMPLETED"
    memory.set_enabled("an", True)
    enqueue(memory, sessions, accepted)
    assert memory.step() is False
    assert provider.sent == []
    enqueue(memory, sessions)
    assert memory.step() is True
    assert len(provider.sent) == 1


def test_configured_local_graphiti_uses_only_the_memory_gemini_key(store, monkeypatch):
    memory, _, sessions = store
    monkeypatch.delenv("ZEP_API_KEY", raising=False)
    monkeypatch.setenv("GRAPHITI_HOST", "falkordb")
    monkeypatch.setenv("GRAPHITI_GEMINI_API_KEY", "memory-model-key")
    service = MemoryService(sessions, memory.engine, Settings())

    assert service.status("an")["provider"] == "graphiti"
    first_user = service.provider.create_user("server-operation-a")
    other_user = service.provider.create_user("server-operation-b")
    assert first_user != other_user
    assert service.provider.create_user("server-operation-a") == first_user
    assert service.provider.create_thread(first_user, "server-operation-a") == first_user
    with pytest.raises(ValueError):
        service.provider.create_thread("cloud-user-id", "server-operation-a")


def test_local_graphiti_loads_dependencies_before_the_first_search():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from app.memory import MemoryService
from app.settings import Settings

modules = {"graphiti_core", "falkordb.asyncio", "google.genai"}
assert not modules & sys.modules.keys()
MemoryService(None, None, Settings(graphiti_host="local", graphiti_gemini_key="fixture"))
assert modules <= sys.modules.keys()
""",
        ],
        check=True,
    )


@pytest.mark.skipif(os.getenv("HOMEMATCH_TEST_FALKORDB") != "1", reason="uses local FalkorDB")
def test_local_graphiti_retrieval_uses_the_original_episode_without_query_embedding(monkeypatch):
    from graphiti_core.embedder.gemini import GeminiEmbedder

    from app.graphiti_memory import GraphitiProvider

    async def no_query_embedding(*_args, **_kwargs):
        pytest.fail("Local FalkorDB retrieval must not call the remote embedder")

    monkeypatch.setattr(GeminiEmbedder, "create", no_query_embedding)
    provider = GraphitiProvider(Settings(graphiti_gemini_key="fixture-only"))
    key = f"local-read-{uuid4().hex}"
    owner = provider.create_user(key)
    other = provider.create_user(f"{key}-other")
    query = "Trong cuộc trò chuyện khác tôi từng kể về một hồ bơi. Hồ bơi đó tên gì?"

    async def seed_episode():
        async with (
            provider._database(3) as database,
            provider._graph(database, owner, timeout=3) as graph,
        ):
            await graph.build_indices_and_constraints()
            await database.select_graph(owner).query(
                "CREATE (:Episodic {uuid: $key, group_id: $owner, name: $key, "
                "content: $content, source: 'message', source_description: 'fixture', "
                "entity_edges: [], created_at: $date, valid_at: $date})",
                {
                    "key": key,
                    "owner": owner,
                    "content": "User: Tôi từng tập bơi ở hồ bơi Cánh Buồm vào sáng chủ nhật.",
                    "date": "2026-12-08T08:00:00+00:00",
                },
            )

    try:
        asyncio.run(seed_episode())
        assert provider.search(other, query, 0.8) == []
        start = monotonic()
        facts = provider.search(owner, query, 0.8)
        print(f"Local memory search={monotonic() - start:.3f}s")
        assert any("Cánh Buồm" in fact for fact in facts)
    finally:
        assert provider.task(provider.delete(owner, key)) == "succeeded"
        assert provider.search(owner, query, 0.8) == []


@pytest.mark.live
@pytest.mark.skipif(os.getenv("HOMEMATCH_TEST_GRAPHITI") != "1", reason="uses Gemini and FalkorDB")
def test_local_graphiti_ingests_recalls_and_deletes_one_vietnamese_episode(monkeypatch):
    from google.genai.models import AsyncModels

    from app.graphiti_memory import GraphitiProvider

    generate = AsyncModels.generate_content
    embed = AsyncModels.embed_content
    generation_calls = embedding_calls = 0

    async def count_generation(self, *args, **kwargs):
        nonlocal generation_calls
        if generation_calls == 10:
            raise AssertionError("Gemini smoke-test quota reached")
        generation_calls += 1
        return await generate(self, *args, **kwargs)

    async def count_embedding(self, *args, **kwargs):
        nonlocal embedding_calls
        embedding_calls += 1
        return await embed(self, *args, **kwargs)

    monkeypatch.setattr(AsyncModels, "generate_content", count_generation)
    monkeypatch.setattr(AsyncModels, "embed_content", count_embedding)
    provider = GraphitiProvider(Settings())
    key = f"synthetic-smoke-{uuid4().hex}"
    user = provider.create_user(key)
    other = provider.create_user(f"{key}-other")
    query = "Tôi từng thuê căn hộ trên đường nào ở Đà Nẵng?"
    try:
        start = monotonic()
        task = provider.ingest(
            provider.create_thread(user, key),
            [{"role": "user", "content": "Tôi từng thuê căn hộ trên đường Trần Phú ở Đà Nẵng."}],
            key,
        )
        ingest_seconds = monotonic() - start
        assert provider.task(task) == "succeeded"
        assert provider.search(other, query, 0.8) == []
        start = monotonic()
        facts = provider.search(user, query, 0.8)
        print(f"ingest={ingest_seconds:.3f}s search={monotonic() - start:.3f}s")
        assert any("trần phú" in fact.lower() for fact in facts), facts
    finally:
        assert provider.task(provider.delete(user, key)) == "succeeded"
        assert provider.search(user, query, 0.8) == []
        print(f"Gemini generate={generation_calls} embed={embedding_calls}")
