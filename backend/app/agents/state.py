"""
LangGraph pipeline state definition.

Uses TypedDict with Annotated fields for the shared state that flows
through all agent nodes. Organized into logical namespaces:
routing, ingestion, fact-checking, synthesis, and meta.
"""

from __future__ import annotations

from typing import Annotated, Any, Optional
from uuid import UUID

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

from app.models.schemas import ArticlePayload, Claim, VerificationResult


class PipelineState(dict):
    """
    Shared state for the multi-agent news verification pipeline.

    This is a TypedDict-compatible dict that flows through every node
    in the LangGraph StateGraph. Each node reads/writes to its
    relevant namespace.

    Keys:
        messages:             LangChain message history (auto-appended)
        next_agent:           Supervisor routing decision
        iteration_count:      Loop guard counter
        raw_payload:          Incoming article data
        is_relevant:          Filter agent decision
        relevance_score:      Semantic similarity score from filter
        claims:               Extracted factual claims
        verification_results: Per-claim verification outcomes
        factuality_score:     Aggregate factuality (0.0–1.0)
        briefing_markdown:    Final synthesized output
        sources_used:         Article IDs contributing to briefing
        session_id:           SSE routing key
        article_id:           DB article UUID
        error:                Error message if pipeline fails
    """
    pass


# Type annotations for StateGraph schema
PIPELINE_STATE_SCHEMA = {
    # ── Routing ──────────────────────────────────────
    "messages": Annotated[list[BaseMessage], add_messages],
    "next_agent": str,
    "iteration_count": int,

    # ── Ingestion ────────────────────────────────────
    "raw_payload": dict,              # ArticlePayload.model_dump()
    "is_relevant": bool,
    "relevance_score": float,

    # ── Fact-Checking ────────────────────────────────
    "claims": list,                   # list[Claim.model_dump()]
    "verification_results": list,     # list[VerificationResult.model_dump()]
    "factuality_score": float,

    # ── Synthesis ────────────────────────────────────
    "briefing_markdown": str,
    "sources_used": list,             # list[str] article IDs

    # ── Meta ─────────────────────────────────────────
    "session_id": str,
    "article_id": str,                # UUID as string
    "error": str,
}


def create_initial_state(
    *,
    session_id: str,
    payload: ArticlePayload,
    article_id: Optional[str] = None,
) -> dict:
    """Create the initial pipeline state for a new article."""
    return {
        "messages": [],
        "next_agent": "filter",
        "iteration_count": 0,
        "raw_payload": payload.model_dump(),
        "is_relevant": True,
        "relevance_score": 0.0,
        "claims": [],
        "verification_results": [],
        "factuality_score": 0.0,
        "briefing_markdown": "",
        "sources_used": [],
        "session_id": session_id,
        "article_id": article_id or "",
        "error": "",
    }
