import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "postgresql+psycopg://homematch:homematch-local-only@localhost:5432/homematch",
        )
    )
    redis_url: str | None = field(
        default_factory=lambda: os.getenv("REDIS_URL") or None, repr=False
    )
    ai_gateway_base_url: str | None = field(
        default_factory=lambda: os.getenv("AI_GATEWAY_BASE_URL") or None
    )
    multi_agent_v2: bool = field(
        default_factory=lambda: os.getenv("HOMEMATCH_MULTI_AGENT_V2", "1") == "1"
    )
    auth_origin: str = field(
        default_factory=lambda: os.getenv("AUTH_ORIGIN", "http://localhost:3030")
    )
    demo_username: str | None = field(default_factory=lambda: os.getenv("DEMO_USERNAME") or None)
    demo_password: str = field(
        default_factory=lambda: os.getenv("DEMO_PASSWORD", "homematch-demo"), repr=False
    )
    model_mode: str = field(default_factory=lambda: os.getenv("MODEL_MODE", "fixture"))
    checkpoint_database_url: str | None = field(
        default_factory=lambda: os.getenv("CHECKPOINT_DATABASE_URL") or None, repr=False
    )
    model_provider: str = field(default_factory=lambda: os.getenv("F01_MODEL_PROVIDER", "openai"))
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    )
    openai_model: str = field(
        default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-5.4-mini-2026-03-17")
    )
    openai_strategy: str = field(default_factory=lambda: os.getenv("OPENAI_STRATEGY", "provider"))
    prompt_variant: str = field(default_factory=lambda: os.getenv("F01_PROMPT_VARIANT", "examples"))
    narrow_deferred_review: bool = field(
        default_factory=lambda: os.getenv("F01_NARROW_DEFERRED_REVIEW") == "1"
    )
    mcp_internal_key: str = field(
        default_factory=lambda: os.getenv(
            "MCP_INTERNAL_KEY", "homematch-compose-local-development"
        ),
        repr=False,
    )
    memory_provider: str | None = field(
        default_factory=lambda: os.getenv("MEMORY_PROVIDER") or None
    )
    zep_key: str | None = field(
        default_factory=lambda: os.getenv("ZEP_API_KEY") or None, repr=False
    )
    graphiti_host: str | None = field(default_factory=lambda: os.getenv("GRAPHITI_HOST") or None)
    graphiti_port: int = field(default_factory=lambda: int(os.getenv("GRAPHITI_PORT", "6379")))
    graphiti_gemini_key: str | None = field(
        default_factory=lambda: os.getenv("GRAPHITI_GEMINI_API_KEY") or None, repr=False
    )
    graphiti_model: str = field(
        default_factory=lambda: os.getenv("GRAPHITI_GEMINI_MODEL", "gemini-3.1-flash-lite")
    )
    benchmark_profile_tool: bool = field(
        default_factory=lambda: os.getenv("F01_BENCHMARK_PATH") == "baseline"
    )
    secure_cookie: bool = field(default_factory=lambda: os.getenv("SECURE_COOKIE") == "1")
    saved_limit_per_search: int = field(
        default_factory=lambda: max(1, int(os.getenv("F03_MAX_SAVED_PER_SEARCH", "100")))
    )
    answer_history_limit: int = field(
        default_factory=lambda: max(1, int(os.getenv("F04_MAX_ANSWER_HISTORY", "20")))
    )
    voi_utilities_low_ratio: float = field(
        default_factory=lambda: float(os.getenv("F04_VOI_UTILITIES_LOW_RATIO", "0.06"))
    )
    voi_utilities_high_ratio: float = field(
        default_factory=lambda: float(os.getenv("F04_VOI_UTILITIES_HIGH_RATIO", "0.22"))
    )
    voi_utilities_occupant_step: float = field(
        default_factory=lambda: float(os.getenv("F04_VOI_UTILITIES_OCCUPANT_STEP", "0.03"))
    )
    voi_parking_low_ratio: float = field(
        default_factory=lambda: float(os.getenv("F04_VOI_PARKING_LOW_RATIO", "0.02"))
    )
    voi_parking_high_ratio: float = field(
        default_factory=lambda: float(os.getenv("F04_VOI_PARKING_HIGH_RATIO", "0.06"))
    )
    catalog_ttl_seconds: int = field(
        default_factory=lambda: max(60, int(os.getenv("F05_CATALOG_TTL_SECONDS", "86400")))
    )
    catalog_sync_interval_seconds: int = field(
        default_factory=lambda: max(30, int(os.getenv("F05_CATALOG_SYNC_INTERVAL_SECONDS", "1800")))
    )
    catalog_page_limit: int = field(
        default_factory=lambda: max(1, int(os.getenv("F05_CATALOG_PAGE_LIMIT", "60")))
    )
    catalog_sync_enabled: bool = field(
        default_factory=lambda: os.getenv("F05_CATALOG_SYNC_ENABLED") == "1"
    )
    auth_rate_limit_max: int = field(
        default_factory=lambda: max(0, int(os.getenv("AUTH_RATE_LIMIT_MAX", "120")))
    )
    auth_rate_limit_window_seconds: int = field(
        default_factory=lambda: max(1, int(os.getenv("AUTH_RATE_LIMIT_WINDOW_SECONDS", "60")))
    )
    guest_retention_seconds: int = field(
        default_factory=lambda: max(0, int(os.getenv("GUEST_RETENTION_SECONDS", "604800")))
    )
    cleanup_interval_seconds: int = field(
        default_factory=lambda: max(10, int(os.getenv("CLEANUP_INTERVAL_SECONDS", "3600")))
    )
    guest_cleanup_enabled: bool = field(
        default_factory=lambda: os.getenv("GUEST_CLEANUP_ENABLED", "1") == "1"
    )
    max_request_body_bytes: int = field(
        default_factory=lambda: max(4096, int(os.getenv("MAX_REQUEST_BODY_BYTES", "262144")))
    )
    max_json_depth: int = field(
        default_factory=lambda: max(8, int(os.getenv("MAX_JSON_DEPTH", "64")))
    )
    catalog_sync_rate_limit_max: int = field(
        default_factory=lambda: max(0, int(os.getenv("CATALOG_SYNC_RATE_LIMIT_MAX", "30")))
    )
    vietmap_api_key: str | None = field(
        default_factory=lambda: os.getenv("VIETMAP_API_KEY") or None, repr=False
    )
    trackasia_api_key: str | None = field(
        default_factory=lambda: os.getenv("TRACKASIA_API_KEY") or None, repr=False
    )
    f05_reranker_enabled: bool = field(
        default_factory=lambda: os.getenv("F05_RERANKER_ENABLED", "0") == "1"
    )
    f05_visual_dedup_dino: bool = field(
        default_factory=lambda: os.getenv("F05_VISUAL_DEDUP_DINO", "0") == "1"
    )

    def selected_memory_provider(self) -> str:
        choice = self.memory_provider
        if choice is None:
            if self.graphiti_host and self.zep_key:
                raise ValueError("Set MEMORY_PROVIDER when both Graphiti and Zep are configured")
            return "graphiti" if self.graphiti_host else "zep" if self.zep_key else "none"
        if choice not in {"none", "graphiti", "zep"}:
            raise ValueError("MEMORY_PROVIDER must be none, graphiti, or zep")
        if choice == "graphiti" and not self.graphiti_host:
            raise ValueError("MEMORY_PROVIDER=graphiti requires GRAPHITI_HOST")
        if choice == "zep" and not self.zep_key:
            raise ValueError("MEMORY_PROVIDER=zep requires ZEP_API_KEY")
        return choice
