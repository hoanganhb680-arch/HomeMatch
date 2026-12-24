import asyncio
import re
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

from falkordb.asyncio import FalkorDB
from google import genai
from google.genai import types
from google.genai.errors import APIError
from graphiti_core import Graphiti
from graphiti_core.cross_encoder.gemini_reranker_client import GeminiRerankerClient
from graphiti_core.driver.falkordb_driver import FalkorDriver
from graphiti_core.embedder.gemini import GeminiEmbedder, GeminiEmbedderConfig
from graphiti_core.llm_client.config import LLMConfig
from graphiti_core.llm_client.gemini_client import GeminiClient
from graphiti_core.nodes import EpisodeType
from graphiti_core.search.search_filters import SearchFilters

from .memory import IngestionRejected

RECALL_LIMIT = 5
RECALL_WORD_LIMIT = 60  # Leave space for the group filter and OR operators in FalkorDB.


class GraphitiProvider:
    """Run Graphiti against a separate local FalkorDB graph per consent epoch."""

    name = "graphiti"

    def __init__(self, settings):
        if not settings.graphiti_gemini_key:
            raise ValueError("GRAPHITI_GEMINI_API_KEY is required with GRAPHITI_HOST")
        self.host = settings.graphiti_host
        self.port = settings.graphiti_port
        self.api_key = settings.graphiti_gemini_key
        self.model = settings.graphiti_model

    @staticmethod
    def _validate_user(user):
        if not re.fullmatch(r"hm_[0-9a-f]{32}", user):
            raise ValueError("Expected a HomeMatch Graphiti graph reference")
        return user

    def create_user(self, key):
        return f"hm_{uuid5(NAMESPACE_URL, f'homematch:memory:{key}').hex}"

    def create_thread(self, user, key):
        # The ledger retains thread identity. Long-term recall shares only an owner's epoch.
        return self._validate_user(user)

    @staticmethod
    def _completed(key):
        return f"graphiti-completed-{uuid5(NAMESPACE_URL, key).hex}"

    def task(self, task_id):
        if not re.fullmatch(r"graphiti-completed-[0-9a-f]{32}", task_id):
            raise ValueError("Expected a completed local Graphiti operation")
        return "succeeded"

    @asynccontextmanager
    async def _database(self, timeout):
        database = FalkorDB(
            host=self.host, port=self.port, socket_timeout=timeout, socket_connect_timeout=timeout
        )
        try:
            yield database
        finally:
            await database.aclose()

    @asynccontextmanager
    async def _graph(self, database, user, *, timeout):
        config = LLMConfig(api_key=self.api_key, model=self.model, small_model=self.model)
        client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(
                timeout=max(1, int(timeout * 1000)),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        try:
            llm = GeminiClient(
                config=config,
                client=client,
                thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
            )
            llm.MAX_RETRIES = 1
            # Outside the running loop, the driver doesn't schedule implicit index writes.
            driver = await asyncio.to_thread(FalkorDriver, falkor_db=database, database=user)
            yield Graphiti(
                graph_driver=driver,
                llm_client=llm,
                embedder=GeminiEmbedder(
                    config=GeminiEmbedderConfig(
                        api_key=self.api_key,
                        embedding_model="gemini-embedding-001",
                        embedding_dim=768,
                    ),
                    client=client,
                ),
                cross_encoder=GeminiRerankerClient(config=config, client=client),
                max_coroutines=1,
            )
        finally:
            await client.aio.aclose()
            client.close()

    def ingest(self, thread, messages, key):
        user = self._validate_user(thread)
        contents = "\n".join(
            f"User: {message['content']}" for message in messages if message["role"] == "user"
        )
        if contents:
            try:
                asyncio.run(asyncio.wait_for(self._ingest(user, contents, key), timeout=50))
            except Exception as error:
                cause = error
                while cause is not None:
                    # Gemini extraction and embedding finish before episode writes. A graph
                    # write or a timeout spanning the full operation has an unknown outcome.
                    if isinstance(cause, APIError):
                        raise IngestionRejected(
                            "Graphiti preparation failed before writing"
                        ) from error
                    cause = cause.__cause__
                raise
        return self._completed(key)

    async def _ingest(self, user, contents, key):
        async with self._database(5) as database:
            exists = user in await database.list_graphs()
            async with self._graph(database, user, timeout=12) as graph:
                if not exists:
                    await graph.build_indices_and_constraints()
                await graph.add_episode(
                    name=key,
                    episode_body=contents,
                    source=EpisodeType.message,
                    source_description="HomeMatch tenant conversation",
                    reference_time=datetime.now(UTC),
                    group_id=user,
                    update_communities=False,
                )

    def search(self, user, query, timeout):
        user = self._validate_user(user)
        return asyncio.run(asyncio.wait_for(self._search(user, query, timeout), timeout=timeout))

    async def _search(self, user, query, timeout):
        words = list(dict.fromkeys(query.split()))
        if len(words) > RECALL_WORD_LIMIT:
            half = RECALL_WORD_LIMIT // 2
            words = words[:half] + words[-half:]
        query = " ".join(words)
        if not query:
            return []
        async with self._database(timeout) as database:
            if user not in await database.list_graphs():
                return []
            # Bind reads to this graph without scheduling index creation.
            driver = await asyncio.to_thread(FalkorDriver, falkor_db=database, database=user)
            ops = driver.search_ops
            search_filter = SearchFilters()
            edges, episodes = await asyncio.gather(
                ops.edge_fulltext_search(driver, query, search_filter, [user], limit=RECALL_LIMIT),
                ops.episode_fulltext_search(
                    driver, query, search_filter, [user], limit=RECALL_LIMIT
                ),
            )
            facts, historical = [], []
            now = datetime.now(UTC)
            for edge in edges:
                if not edge.fact:
                    continue
                until = min((d for d in (edge.invalid_at, edge.expired_at) if d), default=None)
                if until and until <= now:
                    historical.append(f"[Historical fact, ended {until.isoformat()}] {edge.fact}")
                else:
                    facts.append(edge.fact)
            sources = [
                f"[Episode {episode.valid_at.isoformat()}] {episode.content}"
                for episode in episodes
                if episode.content
            ]
            # Include original wording even when extracted facts use a different language.
            ranked = facts[:3] + sources[:2] + facts[3:] + sources[2:] + historical
            return list(dict.fromkeys(ranked))[:RECALL_LIMIT]

    def delete(self, user, key):
        user = self._validate_user(user)
        asyncio.run(asyncio.wait_for(self._delete(user), timeout=5))
        return self._completed(key)

    async def _delete(self, user):
        async with self._database(3) as database:
            if user in await database.list_graphs():
                await database.select_graph(user).delete()
            if user in await database.list_graphs():
                raise RuntimeError("Local graph still exists after deletion")
