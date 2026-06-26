"""
FastAPI dependency injection providers.

Provides access to shared resources (DB pool, Redis, event bus)
via FastAPI's Depends() system.
"""

from __future__ import annotations

from typing import AsyncGenerator

import asyncpg

from app.db.pool import get_pool
from app.services.dedup import DeduplicationBackend, get_dedup_service
from app.services.event_bus import EventBus, event_bus


async def get_db_pool() -> asyncpg.Pool:
    """Dependency: returns the shared asyncpg connection pool."""
    return await get_pool()


async def get_db_connection() -> AsyncGenerator[asyncpg.Connection, None]:
    """Dependency: yields a single connection from the pool."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        yield conn


async def get_dedup() -> DeduplicationBackend:
    """Dependency: returns the deduplication service."""
    return await get_dedup_service()


def get_event_bus() -> EventBus:
    """Dependency: returns the singleton event bus."""
    return event_bus
