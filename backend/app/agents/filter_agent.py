"""
Ingestion/Filter Agent Node.

Strips promotional fluff and irrelevant content using a combination of:
1. Semantic similarity against "noise" reference embeddings
2. LLM-based secondary relevance classification

Emits SSE events at each decision step for real-time observability.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.config import settings
from app.services.embeddings import embed_text, cosine_similarity
from app.services.event_bus import EventType, PipelineEvent, event_bus

logger = logging.getLogger(__name__)

# Reference phrases representing promotional/irrelevant content
NOISE_REFERENCES = [
    "Subscribe to our newsletter for exclusive deals and offers",
    "Click here to buy now with a limited time discount",
    "Follow us on social media for more updates and promotions",
    "This post is sponsored by our advertising partners",
    "Sign up today and get 50% off your first purchase",
    "Check out our affiliate links for great products",
    "Don't miss our flash sale ending tonight",
    "Download our app for free and start saving money",
]

FILTER_SYSTEM_PROMPT = """\
You are a content relevance filter for a news verification pipeline.
Analyze the following text and determine if it is a genuine news article
containing verifiable factual claims, or if it is primarily:
- Promotional/advertising content
- Spam or clickbait
- Opinion without factual assertions
- Too short or fragmented to verify

Respond with a JSON object:
{{
    "is_relevant": true/false,
    "confidence": 0.0-1.0,
    "reasoning": "brief explanation"
}}

Only respond with the JSON object, nothing else.
"""


async def filter_node(state: dict) -> dict:
    """
    Ingestion/Filter agent node.

    Evaluates incoming article for relevance using:
    1. Semantic similarity check against noise reference embeddings
    2. LLM-based content classification for edge cases
    """
    start_time = time.time()
    session_id = state.get("session_id", "")
    payload = state.get("raw_payload", {})
    content = payload.get("content", "")
    title = payload.get("title", "")

    await _emit_thought(
        session_id,
        action="analyzing_content",
        detail=f"Filtering article: {title[:80] or content[:80]}...",
    )

    try:
        # ── Step 1: Semantic noise detection ─────────────
        noise_score = await _compute_noise_score(content)

        await _emit_thought(
            session_id,
            action="noise_score_computed",
            detail=f"Semantic noise score: {noise_score:.3f} (threshold: {settings.relevance_threshold})",
            confidence=1.0 - noise_score,
            data={"noise_score": noise_score},
        )

        if noise_score > settings.relevance_threshold:
            duration_ms = int((time.time() - start_time) * 1000)
            await _emit_thought(
                session_id,
                action="filtered_out_noise",
                detail=f"Article filtered as promotional/noise (score={noise_score:.3f})",
                confidence=noise_score,
                data={"duration_ms": duration_ms, "reason": "semantic_noise"},
            )
            return {
                "is_relevant": False,
                "relevance_score": noise_score,
            }

        # ── Step 2: LLM-based relevance classification ──
        llm_result = await _llm_relevance_check(content[:3000])

        is_relevant = llm_result.get("is_relevant", True)
        llm_confidence = llm_result.get("confidence", 0.5)
        reasoning = llm_result.get("reasoning", "")

        # Combined score: average of semantic and LLM
        relevance_score = (1.0 - noise_score + llm_confidence) / 2.0

        duration_ms = int((time.time() - start_time) * 1000)

        action = "passed_filter" if is_relevant else "filtered_out_llm"
        await _emit_thought(
            session_id,
            action=action,
            detail=(
                f"LLM filter: relevant={is_relevant} | "
                f"confidence={llm_confidence:.2f} | "
                f"reasoning: {reasoning}"
            ),
            confidence=relevance_score,
            data={
                "llm_confidence": llm_confidence,
                "combined_relevance": relevance_score,
                "reasoning": reasoning,
                "duration_ms": duration_ms,
            },
        )

        logger.info(
            "Filter [session=%s] relevant=%s score=%.2f (%.0fms)",
            session_id, is_relevant, relevance_score, duration_ms,
        )

        return {
            "is_relevant": is_relevant,
            "relevance_score": relevance_score,
        }

    except Exception as e:
        logger.error("Filter agent error: %s", e, exc_info=True)
        await _emit_thought(
            session_id,
            action="filter_error",
            detail=f"Filter agent error: {str(e)} — defaulting to relevant",
        )
        return {
            "is_relevant": True,
            "relevance_score": 0.5,
            "error": f"Filter error: {str(e)}",
        }


async def _compute_noise_score(text: str) -> float:
    """
    Compute max cosine similarity between text and noise references.
    Higher score = more likely promotional/noise content.
    """
    try:
        text_embedding = await embed_text(text[:2000])

        max_similarity = 0.0
        for ref in NOISE_REFERENCES:
            ref_embedding = await embed_text(ref)
            sim = cosine_similarity(text_embedding, ref_embedding)
            max_similarity = max(max_similarity, sim)

        return max_similarity
    except Exception as e:
        logger.warning("Noise score computation failed: %s", e)
        return 0.0  # Default to "not noise" on failure


async def _llm_relevance_check(content: str) -> dict:
    """Use Groq LLM to classify content relevance."""
    try:
        llm = ChatGroq(
            model=settings.groq_model_fast,
            api_key=settings.groq_api_key,
            temperature=0.1,
            max_tokens=200,
        )

        messages = [
            SystemMessage(content=FILTER_SYSTEM_PROMPT),
            HumanMessage(content=f"Analyze this content:\n\n{content}"),
        ]

        response = await llm.ainvoke(messages)

        # Parse JSON from response
        import json
        text = response.content.strip()
        # Handle markdown code blocks
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return json.loads(text)

    except Exception as e:
        logger.warning("LLM relevance check failed: %s", e)
        return {"is_relevant": True, "confidence": 0.5, "reasoning": "LLM check failed, defaulting to relevant"}


async def _emit_thought(
    session_id: str,
    *,
    action: str,
    detail: str,
    confidence: float | None = None,
    data: dict | None = None,
) -> None:
    """Emit a filter agent thought event to the SSE bus."""
    await event_bus.publish(
        session_id,
        PipelineEvent(
            event_type=EventType.AGENT_THOUGHT,
            agent="filter",
            action=action,
            data={"detail": detail, **(data or {})},
            confidence=confidence,
        ),
    )
