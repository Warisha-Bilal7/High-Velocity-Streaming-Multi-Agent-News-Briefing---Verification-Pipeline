"""
Fact-Checker Agent Node.

Extracts factual claims from articles and verifies them through:
1. Entity and assertion extraction via structured LLM output
2. Parallel async tool calls (DuckDuckGo web search + internal KB)
3. Per-claim confidence scoring and aggregate factuality computation

Handles LLM timeouts gracefully with asyncio.wait_for().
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
from app.agents.tools import FACT_CHECK_TOOLS, web_search, knowledge_base_lookup
from app.services.event_bus import EventType, PipelineEvent, event_bus

logger = logging.getLogger(__name__)

CLAIM_EXTRACTION_PROMPT = """\
You are an expert claim extractor. Analyze the following news article and extract
all verifiable factual claims. For each claim, identify:
1. The exact claim text
2. The type: "assertion", "statistic", "quote", or "prediction"
3. Key entities mentioned

Respond with a JSON array of claims:
[
    {{
        "text": "The exact factual claim",
        "type": "assertion",
        "entities": ["Entity1", "Entity2"]
    }}
]

Extract between 1-5 of the most important, verifiable claims.
Only respond with the JSON array, nothing else.
"""

VERIFICATION_PROMPT = """\
You are a rigorous fact-checker. Given a factual claim and evidence from web search
and internal knowledge base, determine the veracity of the claim.

## Claim
{claim}

## Web Search Evidence
{web_evidence}

## Knowledge Base Evidence
{kb_evidence}

Analyze the evidence carefully and respond with a JSON object:
{{
    "verdict": "supported" | "refuted" | "insufficient_evidence",
    "confidence": 0.0-1.0,
    "reasoning": "detailed explanation of your verdict"
}}

Only respond with the JSON object, nothing else.
"""


async def fact_check_node(state: dict) -> dict:
    """
    Fact-Checker agent node.

    Extracts claims from article content and verifies each claim
    through parallel web search and KB lookup.
    """
    start_time = time.time()
    session_id = state.get("session_id", "")
    payload = state.get("raw_payload", {})
    content = payload.get("content", "")
    title = payload.get("title", "")
    existing_claims = state.get("claims", [])

    await _emit_thought(
        session_id,
        action="starting_fact_check",
        detail=f"Beginning fact-check for: {title[:80] or 'untitled'}",
    )

    try:
        # ── Step 1: Extract claims (skip if already extracted) ──
        if not existing_claims:
            claims = await _extract_claims(content[:4000], session_id)
            await _emit_thought(
                session_id,
                action="claims_extracted",
                detail=f"Extracted {len(claims)} verifiable claims",
                data={"claims": [c.get("text", "")[:100] for c in claims]},
            )
        else:
            claims = existing_claims

        if not claims:
            await _emit_thought(
                session_id,
                action="no_claims_found",
                detail="No verifiable claims found in article",
            )
            return {
                "claims": [],
                "verification_results": [],
                "factuality_score": 0.5,
            }

        # ── Step 2: Verify each claim in parallel ────────────
        await _emit_thought(
            session_id,
            action="verifying_claims",
            detail=f"Verifying {len(claims)} claims via web search and KB lookup",
        )

        verification_tasks = [
            _verify_claim(claim, session_id, idx)
            for idx, claim in enumerate(claims)
        ]

        # Run with timeout to prevent hanging
        try:
            results = await asyncio.wait_for(
                asyncio.gather(*verification_tasks, return_exceptions=True),
                timeout=60.0,  # 60s total timeout for all claims
            )
        except asyncio.TimeoutError:
            logger.warning("Fact-check timed out for session %s", session_id)
            await _emit_thought(
                session_id,
                action="verification_timeout",
                detail="Claim verification timed out — using partial results",
            )
            results = []

        # Process results, filtering out exceptions
        verification_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error("Claim %d verification failed: %s", i, result)
                verification_results.append({
                    "claim_text": claims[i].get("text", "") if i < len(claims) else "",
                    "verdict": "insufficient_evidence",
                    "confidence": 0.0,
                    "evidence": [],
                    "search_queries": [],
                    "reasoning": f"Verification failed: {str(result)}",
                    "latency_ms": 0,
                })
            else:
                verification_results.append(result)

        # ── Step 3: Compute aggregate factuality score ───
        factuality_score = _compute_factuality(verification_results)

        duration_ms = int((time.time() - start_time) * 1000)

        await _emit_thought(
            session_id,
            action="fact_check_complete",
            detail=(
                f"Fact-check complete: {len(verification_results)} claims verified | "
                f"Factuality score: {factuality_score:.2f} | "
                f"Duration: {duration_ms}ms"
            ),
            confidence=factuality_score,
            data={
                "total_claims": len(claims),
                "verified_count": len(verification_results),
                "factuality_score": factuality_score,
                "verdicts": {r.get("verdict", "unknown") for r in verification_results},
                "duration_ms": duration_ms,
            },
        )

        return {
            "claims": claims,
            "verification_results": verification_results,
            "factuality_score": factuality_score,
        }

    except Exception as e:
        logger.error("Fact-checker error: %s", e, exc_info=True)
        await _emit_thought(
            session_id,
            action="fact_check_error",
            detail=f"Fact-checker error: {str(e)}",
        )
        return {
            "claims": existing_claims,
            "verification_results": [],
            "factuality_score": 0.0,
            "error": f"Fact-check error: {str(e)}",
        }


async def _extract_claims(content: str, session_id: str) -> list[dict]:
    """Extract factual claims from article content using Groq LLM."""
    try:
        llm = ChatGroq(
            model=settings.groq_model_large,
            api_key=settings.groq_api_key,
            temperature=0.1,
            max_tokens=1000,
        )

        messages = [
            SystemMessage(content=CLAIM_EXTRACTION_PROMPT),
            HumanMessage(content=f"Extract claims from:\n\n{content}"),
        ]

        response = await asyncio.wait_for(
            llm.ainvoke(messages),
            timeout=30.0,
        )

        text = response.content.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]

        claims = json.loads(text)
        if isinstance(claims, list):
            return claims[:5]  # Cap at 5 claims
        return []

    except asyncio.TimeoutError:
        logger.warning("Claim extraction timed out for session %s", session_id)
        return []
    except Exception as e:
        logger.error("Claim extraction failed: %s", e)
        return []


async def _verify_claim(
    claim: dict, session_id: str, index: int
) -> dict:
    """Verify a single claim using web search and KB lookup in parallel."""
    claim_text = claim.get("text", "")
    entities = claim.get("entities", [])
    start_time = time.time()

    # Build search query from claim + entities
    search_query = claim_text[:200]
    if entities:
        search_query = f"{' '.join(entities[:3])} {claim_text[:100]}"

    await _emit_thought(
        session_id,
        action=f"verifying_claim_{index + 1}",
        detail=f"Verifying: {claim_text[:100]}...",
        data={"search_query": search_query[:100]},
    )

    # Run web search and KB lookup in parallel
    web_result, kb_result = await asyncio.gather(
        _safe_tool_call(web_search, search_query),
        _safe_tool_call(knowledge_base_lookup, claim_text),
    )

    # LLM verdict
    try:
        llm = ChatGroq(
            model=settings.groq_model_large,
            api_key=settings.groq_api_key,
            temperature=0.1,
            max_tokens=500,
        )

        prompt = VERIFICATION_PROMPT.format(
            claim=claim_text,
            web_evidence=web_result[:2000],
            kb_evidence=kb_result[:1000],
        )

        response = await asyncio.wait_for(
            llm.ainvoke([HumanMessage(content=prompt)]),
            timeout=20.0,
        )

        text = response.content.strip()
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]

        result = json.loads(text)
        latency_ms = int((time.time() - start_time) * 1000)

        return {
            "claim_text": claim_text,
            "verdict": result.get("verdict", "insufficient_evidence"),
            "confidence": min(1.0, max(0.0, result.get("confidence", 0.5))),
            "evidence": [{"type": "web", "content": web_result[:500]},
                         {"type": "kb", "content": kb_result[:500]}],
            "search_queries": [search_query],
            "reasoning": result.get("reasoning", ""),
            "latency_ms": latency_ms,
        }

    except Exception as e:
        latency_ms = int((time.time() - start_time) * 1000)
        return {
            "claim_text": claim_text,
            "verdict": "insufficient_evidence",
            "confidence": 0.3,
            "evidence": [],
            "search_queries": [search_query],
            "reasoning": f"Verification LLM call failed: {str(e)}",
            "latency_ms": latency_ms,
        }


async def _safe_tool_call(tool_fn, query: str) -> str:
    """Execute a tool call with timeout and error handling."""
    try:
        result = await asyncio.wait_for(
            tool_fn.ainvoke(query),
            timeout=15.0,
        )
        return str(result) if result else "No results"
    except asyncio.TimeoutError:
        return "Tool call timed out"
    except Exception as e:
        return f"Tool call error: {str(e)}"


def _compute_factuality(results: list[dict]) -> float:
    """
    Compute aggregate factuality score from verification results.

    Weights:
    - supported: confidence as-is
    - refuted: (1 - confidence) penalty
    - insufficient_evidence: 0.4 baseline
    """
    if not results:
        return 0.5

    scores = []
    for r in results:
        verdict = r.get("verdict", "insufficient_evidence")
        confidence = r.get("confidence", 0.5)

        if verdict == "supported":
            scores.append(confidence)
        elif verdict == "refuted":
            scores.append(1.0 - confidence)
        else:
            scores.append(0.4)

    return sum(scores) / len(scores)


async def _emit_thought(
    session_id: str,
    *,
    action: str,
    detail: str,
    confidence: float | None = None,
    data: dict | None = None,
) -> None:
    """Emit a fact-checker thought event to the SSE bus."""
    await event_bus.publish(
        session_id,
        PipelineEvent(
            event_type=EventType.AGENT_THOUGHT,
            agent="fact_checker",
            action=action,
            data={"detail": detail, **(data or {})},
            confidence=confidence,
        ),
    )
