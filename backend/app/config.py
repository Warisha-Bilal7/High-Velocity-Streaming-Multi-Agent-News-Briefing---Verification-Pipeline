"""
Centralized application configuration via Pydantic Settings.

Loads from .env file with sensible defaults for local development.
Only GROQ_API_KEY is strictly required (free at console.groq.com).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── LLM (Groq — free tier) ──────────────────────────
    groq_api_key: str = ""
    groq_model_large: str = "llama-3.3-70b-versatile"
    groq_model_fast: str = "llama-3.1-8b-instant"

    # ── Embeddings (local HuggingFace) ──────────────────
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384

    # ── PostgreSQL ──────────────────────────────────────
    database_url: str = "postgresql://pipeline:pipeline_secret@localhost:5432/pipeline_db"

    # ── Redis (optional) ────────────────────────────────
    use_redis: bool = False
    redis_url: str = "redis://localhost:6379/0"

    # ── Pipeline Tuning ─────────────────────────────────
    dedup_ttl_seconds: int = 21600  # 6 hours
    relevance_threshold: float = 0.35
    confidence_threshold: float = 0.6
    max_agent_iterations: int = 5

    # ── Server ──────────────────────────────────────────
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: List[str] = ["http://localhost:3000"]
    log_level: str = "info"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors(cls, v: str | list) -> list:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except (json.JSONDecodeError, TypeError):
                return [s.strip() for s in v.split(",")]
        return v


# Singleton — import this everywhere
settings = Settings()
