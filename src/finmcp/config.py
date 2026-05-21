"""Application configuration, loaded from environment / ``.env``."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# src/finmcp/config.py -> finmcp -> src -> repo root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"


class Settings(BaseSettings):
    """Strongly-typed application settings."""

    # ---- LLM ----
    anthropic_api_key: str = Field(default="", description="Anthropic API key.")
    anthropic_model: str = "claude-sonnet-4-6"

    # ---- Financial data provider ----
    data_provider: str = Field(default="mock", description="'mock' or 'yfinance'.")

    # ---- OAuth 2.0 / JWT ----
    jwt_secret: str = "dev-only-change-me-to-a-long-random-string"
    jwt_issuer: str = "financial-mcp"
    access_token_ttl_seconds: int = 3600

    # ---- MCP server ----
    mcp_server_host: str = "0.0.0.0"
    mcp_server_port: int = 8080

    # ---- Relevance filter ----
    # token_budget caps the observation context; min_score is an optional hard
    # relevance floor (0.0 disables it, leaving the budget as the sole trimmer).
    relevance_token_budget: int = 420
    relevance_min_score: float = 0.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached :class:`Settings` instance."""
    return Settings()
