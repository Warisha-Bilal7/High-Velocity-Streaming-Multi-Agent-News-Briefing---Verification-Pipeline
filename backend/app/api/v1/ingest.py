"""
Article ingestion endpoint — POST /api/v1/ingest

Accepts articles, runs deduplication, generates embeddings,
persists to PostgreSQL, and kicks off the LangGraph agent pipeline.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.agents.graph import get_compiled_graph
from app.agents.state import create_initial_state
from app.models.schemas import ArticlePayload, IngestRequest, IngestResponse
from app.services.dedup import get_dedup_service
from app.services.embeddings import embed_text
from app.services.event_bus import EventType, PipelineEvent, event_bus

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/ingest", response_model=IngestResponse)
async def ingest_article(
    request: IngestRequest,
    background_tasks: BackgroundTasks,
) -> IngestResponse:
    """
    Ingest a single article into the pipeline.

    1. Check deduplication (URL + content SimHash)
    2. Generate embedding
    3. Persist to PostgreSQL
    4. Launch LangGraph pipeline in background
    5. Return session_id for SSE streaming
    """
    session_id = str(uuid.uuid4())

    # ── Step 1: Deduplication ────────────────────────
    dedup = await get_dedup_service()
    dedup_result = await dedup.check_and_set(request.url, request.content)

    if dedup_result.is_duplicate:
        logger.info(
            "Duplicate detected (%s): %s",
            dedup_result.duplicate_type, request.url[:80],
        )
        await event_bus.publish(
            session_id,
            PipelineEvent(
                event_type=EventType.STATUS,
                agent="system",
                action="duplicate_detected",
                data={
                    "detail": f"Article is a duplicate ({dedup_result.duplicate_type})",
                    "url": request.url,
                    "duplicate_key": dedup_result.duplicate_key,
                },
            ),
        )
        return IngestResponse(
            session_id=session_id,
            is_duplicate=True,
            duplicate_type=dedup_result.duplicate_type,
            message=f"Duplicate article detected ({dedup_result.duplicate_type})",
        )

    # ── Step 2: Generate embedding & content hash ────
    content_hash = hashlib.sha256(request.content.encode()).hexdigest()

    try:
        embedding = await embed_text(request.content[:2000])
    except Exception as e:
        logger.warning("Embedding generation failed: %s", e)
        embedding = None

    # ── Step 3: Persist to database ──────────────────
    article_id = None
    try:
        from app.db.repositories import ArticleRepository
        from app.services.dedup import _compute_simhash

        article_id = await ArticleRepository.insert(
            url=request.url,
            title=request.title or request.content[:100],
            raw_content=request.content,
            cleaned_content=None,
            source_type=request.source_type,
            embedding=embedding,
            content_hash=content_hash,
            simhash=_compute_simhash(request.content),
        )
        logger.info("Article persisted: %s → %s", request.url[:60], article_id)
    except Exception as e:
        logger.warning("Database persistence failed (continuing): %s", e)

    # ── Step 4: Launch pipeline in background ────────
    payload = ArticlePayload(
        url=request.url,
        title=request.title or request.content[:100],
        content=request.content,
        source_type=request.source_type,
        content_hash=content_hash,
    )

    background_tasks.add_task(
        _run_pipeline,
        session_id=session_id,
        payload=payload,
        article_id=str(article_id) if article_id else "",
    )

    await event_bus.publish(
        session_id,
        PipelineEvent(
            event_type=EventType.STATUS,
            agent="system",
            action="pipeline_started",
            data={
                "detail": f"Pipeline started for: {request.url[:80]}",
                "article_id": str(article_id) if article_id else None,
            },
        ),
    )

    return IngestResponse(
        article_id=article_id,
        session_id=session_id,
        message="Article accepted — pipeline running. Stream events via /api/v1/stream?session_id=" + session_id,
    )


async def _run_pipeline(
    *,
    session_id: str,
    payload: ArticlePayload,
    article_id: str,
) -> None:
    """Execute the LangGraph agent pipeline (runs in background)."""
    try:
        graph = await get_compiled_graph()

        initial_state = create_initial_state(
            session_id=session_id,
            payload=payload,
            article_id=article_id,
        )

        config = {"configurable": {"thread_id": session_id}}

        # Run the graph
        final_state = await graph.ainvoke(initial_state, config=config)

        # ── Persist results ──────────────────────────
        briefing_md = final_state.get("briefing_markdown", "")
        if briefing_md and article_id:
            try:
                from app.db.repositories import ArticleRepository, BriefingRepository

                # Update article status
                import uuid as uuid_mod
                aid = uuid_mod.UUID(article_id)
                await ArticleRepository.update_status(
                    aid,
                    "synthesized" if briefing_md else "verified",
                    factuality_score=final_state.get("factuality_score"),
                    relevance_score=final_state.get("relevance_score"),
                )

                # Save briefing
                if briefing_md:
                    await BriefingRepository.insert(
                        session_id=session_id,
                        title=payload.title or "Untitled Briefing",
                        markdown_content=briefing_md,
                        summary=briefing_md[:300],
                        overall_confidence=final_state.get("factuality_score", 0.0),
                        article_ids=[aid],
                    )
            except Exception as e:
                logger.warning("Result persistence failed: %s", e)

        # Signal completion
        await event_bus.publish(
            session_id,
            PipelineEvent(
                event_type=EventType.STATUS,
                agent="system",
                action="pipeline_complete",
                data={
                    "detail": "Pipeline execution complete",
                    "factuality_score": final_state.get("factuality_score", 0.0),
                    "is_relevant": final_state.get("is_relevant", True),
                    "claims_count": len(final_state.get("claims", [])),
                    "has_briefing": bool(briefing_md),
                },
            ),
        )

        logger.info("Pipeline complete for session %s", session_id)

    except Exception as e:
        logger.error("Pipeline execution failed: %s", e, exc_info=True)
        await event_bus.publish(
            session_id,
            PipelineEvent(
                event_type=EventType.ERROR,
                agent="system",
                action="pipeline_error",
                data={"detail": f"Pipeline failed: {str(e)}"},
            ),
        )
    finally:
        # End the SSE session after a small delay (let final events flush)
        import asyncio
        await asyncio.sleep(1)
        await event_bus.end_session(session_id)
