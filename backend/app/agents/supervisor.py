"""
Supervisor/Router Node — the brain of the multi-agent pipeline.

Evaluates the current pipeline state, manages transitions, and routes
tasks dynamically based on agent performance and confidence thresholds.
Uses structured output (tool-calling) for deterministic routing decisions.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.config import settings
from app.services.event_bus import EventBus, EventType, PipelineEvent, event_bus

logger = logging.getLogger(__name__)

SUPERVISOR_SYSTEM_PROMPT = """\
You are the Supervisor of a multi-agent news verification pipeline. Your role is to
evaluate the current state of article processing and decide which agent should act next.

## Available Agents
- **filter**: Analyzes incoming articles for relevance, strips promotional content
- **fact_check**: Extracts claims and verifies them against web sources and internal KB
- **synthesize**: Generates a final verified briefing from processed articles
- **FINISH**: Pipeline is complete, no more processing needed

## Decision Rules
1. If the article has NOT been filtered yet → route to "filter"
2. If the article was filtered as irrelevant (is_relevant=false) → route to "FINISH"
3. If the article is relevant but has NO claims extracted yet → route to "fact_check"
4. If claims are verified but factuality_score < {confidence_threshold} → route to "fact_check" (re-verify)
5. If claims are verified with acceptable confidence → route to "synthesize"
6. If a briefing has been generated → route to "FINISH"
7. If iteration_count >= {max_iterations} → route to "FINISH" (safety limit)

## Current State
- iteration_count: {{iteration_count}}
- is_relevant: {{is_relevant}}
- claims_count: {{claims_count}}
- verification_count: {{verification_count}}
- factuality_score: {{factuality_score}}
- briefing_exists: {{briefing_exists}}
- error: {{error}}

Respond with ONLY the next agent name: filter, fact_check, synthesize, or FINISH
"""


async def supervisor_node(state: dict) -> dict:
    """
    Supervisor/Router node for the LangGraph pipeline.

    Evaluates pipeline state and returns a routing decision.
    Emits SSE events for real-time observability.
    """
    start_time = time.time()
    session_id = state.get("session_id", "")
    iteration = state.get("iteration_count", 0)

    # ── Safety: max iteration guard ──────────────────────
    if iteration >= settings.max_agent_iterations:
        logger.warning(
            "Session %s hit max iterations (%d) — forcing FINISH",
            session_id, iteration,
        )
        await _emit_thought(
            session_id,
            action="max_iterations_reached",
            detail=f"Forcing completion after {iteration} iterations",
        )
        return {
            "next_agent": "FINISH",
            "iteration_count": iteration + 1,
        }

    # ── Evaluate state for routing ───────────────────────
    is_relevant = state.get("is_relevant", True)
    claims = state.get("claims", [])
    verification_results = state.get("verification_results", [])
    factuality_score = state.get("factuality_score", 0.0)
    briefing_markdown = state.get("briefing_markdown", "")
    error = state.get("error", "")

    # Deterministic routing logic (fast path — no LLM call needed)
    next_agent = _determine_route(
        iteration=iteration,
        is_relevant=is_relevant,
        claims=claims,
        verification_results=verification_results,
        factuality_score=factuality_score,
        briefing_markdown=briefing_markdown,
        error=error,
    )

    duration_ms = int((time.time() - start_time) * 1000)

    await _emit_thought(
        session_id,
        action=f"route_to_{next_agent.lower()}",
        detail=(
            f"Iteration {iteration + 1}/{settings.max_agent_iterations} | "
            f"Relevant: {is_relevant} | Claims: {len(claims)} | "
            f"Verified: {len(verification_results)} | "
            f"Factuality: {factuality_score:.2f} | "
            f"→ Routing to: {next_agent}"
        ),
        confidence=factuality_score if factuality_score > 0 else None,
        data={
            "routing_decision": next_agent,
            "iteration": iteration + 1,
            "duration_ms": duration_ms,
        },
    )

    logger.info(
        "Supervisor [session=%s, iter=%d] → %s (%.0fms)",
        session_id, iteration + 1, next_agent, duration_ms,
    )

    return {
        "next_agent": next_agent,
        "iteration_count": iteration + 1,
    }


def _determine_route(
    *,
    iteration: int,
    is_relevant: bool,
    claims: list,
    verification_results: list,
    factuality_score: float,
    briefing_markdown: str,
    error: str,
) -> str:
    """
    Deterministic routing logic based on pipeline state.
    No LLM call needed — pure state machine transitions.
    """
    if error:
        return "FINISH"

    if iteration == 0:
        return "filter"

    if not is_relevant:
        return "FINISH"

    if not claims:
        return "fact_check"

    if not verification_results:
        return "fact_check"

    if verification_results and factuality_score < settings.confidence_threshold:
        # Only re-route once for re-verification
        if iteration < 3:
            return "fact_check"

    if not briefing_markdown and verification_results:
        return "synthesize"

    return "FINISH"


def route_decision(state: dict) -> str:
    """
    Conditional edge function for LangGraph.
    Returns the next node name based on supervisor's decision.
    """
    return state.get("next_agent", "FINISH")


async def _emit_thought(
    session_id: str,
    *,
    action: str,
    detail: str,
    confidence: float | None = None,
    data: dict | None = None,
) -> None:
    """Emit a supervisor thought event to the SSE bus."""
    await event_bus.publish(
        session_id,
        PipelineEvent(
            event_type=EventType.AGENT_THOUGHT,
            agent="supervisor",
            action=action,
            data={"detail": detail, **(data or {})},
            confidence=confidence,
        ),
    )
