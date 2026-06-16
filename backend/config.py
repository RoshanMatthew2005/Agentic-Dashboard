"""Application settings loaded from environment variables."""

from __future__ import annotations

from typing import List

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM — at least one API key must be set
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    llm_model: str = ""  # auto-detected if empty
    llm_max_tokens: int = 4096
    llm_temperature: float = 0.0
    llm_request_timeout_seconds: float = 30.0

    @property
    def llm_provider(self) -> str:
        """Return 'anthropic' or 'openai' based on which key is available."""
        if self.anthropic_api_key:
            return "anthropic"
        if self.openai_api_key:
            return "openai"
        raise ValueError(
            "No LLM API key configured. Set ANTHROPIC_API_KEY or OPENAI_API_KEY in .env"
        )

    @property
    def effective_llm_model(self) -> str:
        """Return the model ID, with sensible defaults per provider."""
        if self.llm_model:
            return self.llm_model
        if self.llm_provider == "anthropic":
            return "claude-sonnet-4-20250514"
        return "gpt-5.4-nano"

    # Databases
    leads_db_url: str
    operations_db_url: str
    risk_db_url: str
    audit_db_url: str

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_cors_origins: List[str] = ["http://localhost:5173"]

    # Auth
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 60

    # Pipeline
    max_query_rows: int = 10000
    session_token_budget: int = 50000
    pipeline_timeout_seconds: int = 120
    cache_ttl_seconds: int = 300
    schema_cache_ttl_seconds: int = 3600

    # Rate Limiting
    rate_limit_requests_per_minute: int = 30

    # Auto-retry
    enable_auto_retry: bool = True
    max_pipeline_retries: int = 1

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
