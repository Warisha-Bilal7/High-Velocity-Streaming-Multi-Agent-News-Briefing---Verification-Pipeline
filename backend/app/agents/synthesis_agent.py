"""
Synthesis Agent Node.

Aggregates multi-source verified claims into a cohesive, structured
markdown briefing. Streams tokens via the event bus for real-time
frontend rendering.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.config import settings
from app.services.event_bus import EventType, PipelineEvent, event_bus

logger = logging.getLogger(__name__)

SYNTHESIS_PROMPT = """\
You are an expert news analyst and briefing writer. Given verified factual claims
from a news article, synthesize them into a professional, structured markdown briefing.

## Article Information
- Title: {title}
- Source: {source_url}
- Source Type: {source_type}

## Verified Claims and Evidence
{claims_section}

## Overall Factuality Score: {factuality_score:.0%}

## Instructions
Create a structured markdown briefing with these sections:
1. **📋 Executive Summary** — 2-3 sentence overview
2. **✅ Verified Facts** — Bullet points of supported claims with confidence scores
3. **⚠️ Disputed/Unverified** — Claims that couldn't be fully verified (if any)
4. **🔍 Key Entities** — Important people, organizations, locations mentioned
5. **📊 Confidence Assessment** — Overall reliability analysis
6. **📎 Sources** — Attribution and source links

Write in a clear, professional tone. Use markdown formatting extensively.
Be precise about confidence levels and distinguish between verified and unverified information.
"""


async def synthesis_node(state: dict) -> dict:
    """
    Synthesis agent node.

    Generates a structured markdown briefing from verified claims.
    Streams tokens in real-time for frontend display.
    """
    start_time = time.time()
    session_id = state.get("session_id", "")
    payload = state.get("raw_payload", {})
    claims = state.get("claims", [])
    verification_results = state.get("verification_results", [])
    factuality_score = state.get("factuality_score", 0.5)
    article_id = state.get("article_id", "")

    title = payload.get("title", "Untitled Article")
    source_url = payload.get("url", "Unknown")
    source_type = payload.get("source_type", "unknown")

    await _emit_thought(
        session_id,
        action="starting_synthesis",
        detail=f"Synthesizing briefing for: {title[:80]}",
    )

    try:
        # Build claims section for the prompt
        claims_section = _build_claims_section(claims, verification_results)

        # ── Stream the briefing generation ───────────────
        await event_bus.publish(
            session_id,
            PipelineEvent(
                event_type=EventType.STATUS,
                agent="synthesis",
                action="briefing_stream_start",
                data={"detail": "Starting briefing generation..."},
            ),
        )

        llm = ChatGroq(
            model=settings.groq_model_large,
            api_key=settings.groq_api_key,
            temperature=0.3,
            max_tokens=2000,
        )

        prompt = SYNTHESIS_PROMPT.format(
            title=title,
            source_url=source_url,
            source_type=source_type,
            claims_section=claims_section,
            factuality_score=factuality_score,
        )

        messages = [
            SystemMessage(content="You are an expert news briefing writer. Output clean markdown."),
            HumanMessage(content=prompt),
        ]

        # Stream tokens for real-time rendering
        briefing_chunks: list[str] = []
        chunk_buffer = ""

        async for chunk in llm.astream(messages):
            token = chunk.content
            if token:
                chunk_buffer += token
                briefing_chunks.append(token)

                # Emit every ~50 chars or on newlines for smooth streaming
                if len(chunk_buffer) >= 50 or "\n" in chunk_buffer:
                    await event_bus.publish(
                        session_id,
                        PipelineEvent(
                            event_type=EventType.BRIEFING_CHUNK,
                            agent="synthesis",
                            action="token_stream",
                            data={"chunk": chunk_buffer},
                        ),
                    )
                    chunk_buffer = ""

        # Flush remaining buffer
        if chunk_buffer:
            await event_bus.publish(
                session_id,
                PipelineEvent(
                    event_type=EventType.BRIEFING_CHUNK,
                    agent="synthesis",
                    action="token_stream",
                    data={"chunk": chunk_buffer},
                ),
            )

        briefing_markdown = "".join(briefing_chunks)
        duration_ms = int((time.time() - start_time) * 1000)

        # Signal briefing complete
        await event_bus.publish(
            session_id,
            PipelineEvent(
                event_type=EventType.STATUS,
                agent="synthesis",
                action="briefing_stream_complete",
                data={
                    "detail": "Briefing generation complete",
                    "duration_ms": duration_ms,
                    "char_count": len(briefing_markdown),
                },
            ),
        )

        await _emit_thought(
            session_id,
            action="synthesis_complete",
            detail=(
                f"Briefing synthesized: {len(briefing_markdown)} chars | "
                f"Duration: {duration_ms}ms"
            ),
            confidence=factuality_score,
            data={"duration_ms": duration_ms},
        )

        return {
            "briefing_markdown": briefing_markdown,
            "sources_used": [article_id] if article_id else [],
        }

    except Exception as e:
        logger.error("Synthesis error: %s", e, exc_info=True)
        await _emit_thought(
            session_id,
            action="synthesis_error",
            detail=f"Synthesis failed: {str(e)}",
        )

        # Generate fallback briefing
        fallback = _generate_fallback_briefing(
            title, source_url, claims, verification_results, factuality_score
        )
        return {
            "briefing_markdown": fallback,
            "sources_used": [article_id] if article_id else [],
            "error": f"Synthesis error (fallback used): {str(e)}",
        }


def _build_claims_section(claims: list[dict], results: list[dict]) -> str:
    """Build a formatted claims section for the synthesis prompt."""
    if not claims:
        return "No claims were extracted from this article."

    sections = []
    for i, claim in enumerate(claims):
        claim_text = claim.get("text", "Unknown claim")
        claim_type = claim.get("type", "assertion")
        entities = claim.get("entities", [])

        # Match with verification result
        result = results[i] if i < len(results) else None

        section = f"### Claim {i + 1} ({claim_type})\n"
        section += f"**Statement:** {claim_text}\n"
        if entities:
            section += f"**Entities:** {', '.join(entities)}\n"

        if result:
            verdict = result.get("verdict", "unknown")
            confidence = result.get("confidence", 0.0)
            reasoning = result.get("reasoning", "")
            section += f"**Verdict:** {verdict} (confidence: {confidence:.0%})\n"
            if reasoning:
                section += f"**Reasoning:** {reasoning}\n"
        else:
            section += "**Verdict:** Not yet verified\n"

        sections.append(section)

    return "\n".join(sections)


def _generate_fallback_briefing(
    title: str,
    source_url: str,
    claims: list[dict],
    results: list[dict],
    factuality_score: float,
) -> str:
    """Generate a basic fallback briefing when LLM streaming fails."""
    lines = [
        f"# 📋 News Briefing: {title}",
        "",
        f"**Source:** [{source_url}]({source_url})",
        f"**Confidence:** {factuality_score:.0%}",
        "",
        "## ✅ Verified Claims",
        "",
    ]

    for i, claim in enumerate(claims):
        result = results[i] if i < len(results) else None
        emoji = "✅" if result and result.get("verdict") == "supported" else "⚠️"
        confidence = result.get("confidence", 0) if result else 0
        lines.append(f"- {emoji} {claim.get('text', 'N/A')} ({confidence:.0%})")

    lines.extend([
        "",
        "---",
        "*This is a fallback briefing generated due to a synthesis error.*",
    ])

    return "\n".join(lines)


async def _emit_thought(
    session_id: str,
    *,
    action: str,
    detail: str,
    confidence: float | None = None,
    data: dict | None = None,
) -> None:
    """Emit a synthesis agent thought event to the SSE bus."""
    await event_bus.publish(
        session_id,
        PipelineEvent(
            event_type=EventType.AGENT_THOUGHT,
            agent="synthesis",
            action=action,
            data={"detail": detail, **(data or {})},
            confidence=confidence,
        ),
    )
