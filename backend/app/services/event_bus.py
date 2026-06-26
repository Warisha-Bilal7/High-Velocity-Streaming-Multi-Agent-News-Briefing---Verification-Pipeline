"""
Async event bus for Server-Sent Events (SSE) streaming.

Provides a session-keyed pub/sub system using asyncio.Queue.
Each SSE client subscribes to a session_id and receives events
as they are published by agent nodes during pipeline execution.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, AsyncGenerator, Optional

logger = logging.getLogger(__name__)


class EventType(str, Enum):
    """SSE event types that the frontend listens for."""
    AGENT_THOUGHT = "agent_thought"
    BRIEFING_CHUNK = "briefing_chunk"
    STATUS = "status"
    ERROR = "error"
    HEARTBEAT = "heartbeat"


@dataclass
class PipelineEvent:
    """A single event emitted by the agent pipeline."""
    event_type: EventType
    agent: str                          # supervisor, filter, fact_checker, synthesis
    action: str                         # human-readable action description
    data: dict[str, Any] = field(default_factory=dict)
    confidence: Optional[float] = None
    timestamp: float = field(default_factory=time.time)
    sequence_id: int = 0

    def to_dict(self) -> dict:
        return {
            "event_type": self.event_type.value,
            "agent": self.agent,
            "action": self.action,
            "data": self.data,
            "confidence": self.confidence,
            "timestamp": self.timestamp,
            "sequence_id": self.sequence_id,
        }


class EventBus:
    """
    In-process async event bus with session-keyed subscriptions.

    Each SSE connection subscribes with a session_id and receives
    a dedicated asyncio.Queue. Events published to that session_id
    are fanned out to all subscribers.
    """

    def __init__(self):
        self._subscribers: dict[str, list[asyncio.Queue]] = {}
        self._sequence_counters: dict[str, int] = {}
        self._lock = asyncio.Lock()

    async def subscribe(
        self, session_id: str, max_queue_size: int = 1000
    ) -> AsyncGenerator[PipelineEvent, None]:
        """
        Subscribe to events for a session. Yields PipelineEvent instances.
        Automatically cleans up on generator exit (client disconnect).
        """
        queue: asyncio.Queue[Optional[PipelineEvent]] = asyncio.Queue(
            maxsize=max_queue_size
        )

        async with self._lock:
            if session_id not in self._subscribers:
                self._subscribers[session_id] = []
            self._subscribers[session_id].append(queue)
            logger.info(
                "SSE subscriber added for session %s (total=%d)",
                session_id,
                len(self._subscribers[session_id]),
            )

        try:
            while True:
                event = await queue.get()
                if event is None:
                    # Sentinel — session ended
                    break
                yield event
        finally:
            async with self._lock:
                if session_id in self._subscribers:
                    self._subscribers[session_id] = [
                        q for q in self._subscribers[session_id] if q is not queue
                    ]
                    if not self._subscribers[session_id]:
                        del self._subscribers[session_id]
                        self._sequence_counters.pop(session_id, None)
            logger.info("SSE subscriber removed for session %s", session_id)

    async def publish(self, session_id: str, event: PipelineEvent) -> None:
        """Publish an event to all subscribers of a session."""
        async with self._lock:
            # Assign sequence number
            counter = self._sequence_counters.get(session_id, 0) + 1
            self._sequence_counters[session_id] = counter
            event.sequence_id = counter

            queues = self._subscribers.get(session_id, [])

        for queue in queues:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                logger.warning(
                    "Event queue full for session %s — dropping oldest event",
                    session_id,
                )
                try:
                    queue.get_nowait()  # Drop oldest
                    queue.put_nowait(event)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass

    async def broadcast(self, event: PipelineEvent) -> None:
        """Broadcast an event to ALL active sessions."""
        async with self._lock:
            all_sessions = list(self._subscribers.keys())
        for session_id in all_sessions:
            await self.publish(session_id, event)

    async def end_session(self, session_id: str) -> None:
        """Send sentinel to all subscribers, signaling session end."""
        async with self._lock:
            queues = self._subscribers.get(session_id, [])
        for queue in queues:
            try:
                queue.put_nowait(None)
            except asyncio.QueueFull:
                pass

    @property
    def active_sessions(self) -> list[str]:
        return list(self._subscribers.keys())


# Singleton event bus
event_bus = EventBus()
