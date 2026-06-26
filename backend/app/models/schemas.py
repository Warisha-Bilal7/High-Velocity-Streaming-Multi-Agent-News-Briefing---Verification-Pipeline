"""
Pydantic request/response models for the API and agent pipeline.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


# ── Request Models ───────────────────────────────────────

class IngestRequest(BaseModel):
    """Request body for article ingestion."""
    url: str = Field(..., description="Article URL")
    title: str = Field(default="", description="Article title (auto-extracted if empty)")
    content: str = Field(..., min_length=10, description="Article text content")
    source_type: str = Field(default="manual", description="Source type: rss, blog, social, manual")


class BatchIngestRequest(BaseModel):
    """Request body for batch article ingestion."""
    articles: list[IngestRequest] = Field(..., min_length=1, max_length=50)


# ── Response Models ──────────────────────────────────────

class IngestResponse(BaseModel):
    """Response after article ingestion."""
    article_id: Optional[UUID] = None
    session_id: str
    is_duplicate: bool = False
    duplicate_type: Optional[str] = None
    message: str


class BriefingSummary(BaseModel):
    """Brief summary of a briefing for list endpoints."""
    id: UUID
    session_id: str
    title: str
    summary: Optional[str]
    overall_confidence: float
    article_count: int
    created_at: datetime


class BriefingDetail(BaseModel):
    """Full briefing with markdown content."""
    id: UUID
    session_id: str
    title: str
    markdown_content: str
    summary: Optional[str]
    overall_confidence: float
    article_count: int
    metadata: dict[str, Any] = {}
    created_at: datetime


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = "healthy"
    version: str = "1.0.0"
    services: dict[str, str] = {}


# ── Agent Pipeline Internal Models ───────────────────────

class ArticlePayload(BaseModel):
    """Structured article data flowing through the pipeline."""
    url: str
    title: str
    content: str
    source_type: str
    content_hash: str = ""
    simhash: int = 0
    article_id: Optional[UUID] = None


class Claim(BaseModel):
    """A single factual claim extracted from an article."""
    text: str
    claim_type: str = "assertion"    # assertion, statistic, quote, prediction
    entities: list[str] = []
    claim_id: Optional[UUID] = None


class VerificationResult(BaseModel):
    """Result of verifying a single claim."""
    claim_text: str
    verdict: str                     # supported, refuted, insufficient_evidence
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[dict[str, Any]] = []
    search_queries: list[str] = []
    reasoning: str = ""
    latency_ms: int = 0


class AgentThought(BaseModel):
    """An agent's reasoning step for SSE streaming."""
    agent: str
    action: str
    detail: str = ""
    confidence: Optional[float] = None
    data: dict[str, Any] = {}
    timestamp: float = 0.0
