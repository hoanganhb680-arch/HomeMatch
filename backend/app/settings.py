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
    auth_origin: str = field(
        default_factory=lambda: os.getenv("AUTH_ORIGIN", "http://localhost:3030")
    )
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
    mcp_internal_key: str = field(
        default_factory=lambda: os.getenv(
            "MCP_INTERNAL_KEY", "homematch-compose-local-development"
        ),
        repr=False,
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
