"""
Async PostgreSQL connection pool with pgvector type registration.

Provides a managed pool that automatically registers the vector type
codec on each new connection, enabling seamless numpy ↔ pgvector round-trips.
"""

from __future__ import annotations

import logging
from typing import Optional

import asyncpg
from pgvector.asyncpg import register_vector

from app.config import settings

logger = logging.getLogger(__name__)

_pool: Optional[asyncpg.Pool] = None


async def _init_connection(conn: asyncpg.Connection) -> None:
    """Register pgvector type codec on every new connection."""
    await register_vector(conn)


async def get_pool() -> asyncpg.Pool:
    """Return the shared connection pool, creating it on first access."""
    global _pool
    if _pool is None:
        logger.info("Creating asyncpg connection pool → %s", settings.database_url)
        _pool = await asyncpg.create_pool(
            dsn=settings.database_url,
            min_size=2,
            max_size=10,
            init=_init_connection,
            command_timeout=30,
        )
        logger.info("Connection pool ready (min=2, max=10)")
    return _pool


async def close_pool() -> None:
    """Gracefully close the connection pool."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("Connection pool closed")
