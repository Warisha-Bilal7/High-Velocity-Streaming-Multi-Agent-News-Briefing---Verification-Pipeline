"""
SSE streaming endpoint — GET /api/v1/stream

Streams live agent thoughts, briefing tokens, and status events
to the frontend using Server-Sent Events (EventSourceResponse).
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterable

from fastapi import APIRouter, Query, Request
from sse_starlette.sse import EventSourceResponse

from app.services.event_bus import event_bus, PipelineEvent

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/stream")
async def stream_events(
    request: Request,
    session_id: str = Query(..., description="Session ID from /ingest response"),
) -> EventSourceResponse:
    """
    Stream pipeline events for a session via Server-Sent Events.

    Event types:
    - agent_thought: Node transitions, tool calls, confidence scores
    - briefing_chunk: Incremental markdown tokens from synthesis
    - status: Pipeline phase changes, completion, errors
    - error: Pipeline-level errors
    - heartbeat: Keep-alive pings

    Usage:
        const eventSource = new EventSource('/api/v1/stream?session_id=<id>');
        eventSource.addEventListener('agent_thought', (e) => { ... });
        eventSource.addEventListener('briefing_chunk', (e) => { ... });
    """
    logger.info("SSE connection opened for session %s", session_id)

    async def event_generator() -> AsyncIterable[dict]:
        """
        Async generator yielding SSE-formatted events.
        Includes heartbeat to keep connection alive through proxies.
        """
        heartbeat_interval = 15  # seconds
        last_heartbeat = asyncio.get_event_loop().time()

        async for event in event_bus.subscribe(session_id):
            # Check if client disconnected
            if await request.is_disconnected():
                logger.info("SSE client disconnected for session %s", session_id)
                break

            yield {
                "event": event.event_type.value,
                "id": str(event.sequence_id),
                "retry": 5000,
                "data": json.dumps(event.to_dict(), default=str),
            }

            # Check if pipeline signaled completion
            if (
                event.event_type.value in ("status", "error")
                and event.action in ("pipeline_complete", "pipeline_error")
            ):
                # Send a final "done" event
                yield {
                    "event": "done",
                    "data": json.dumps({"detail": "Stream ended"}),
                }
                break

    return EventSourceResponse(
        event_generator(),
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
