"""
FastAPI application factory — the main entry point.

Configures:
- Lifespan context manager (init/shutdown for DB, Redis, embedding model)
- CORS middleware for Next.js frontend
- API v1 routes
- Health check endpoint
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models.schemas import HealthResponse

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan — handles startup and shutdown.

    Startup:
      1. Initialize asyncpg connection pool (if DB available)
      2. Initialize dedup service (Redis or in-memory)
      3. Pre-load embedding model
      4. Compile LangGraph pipeline

    Shutdown:
      1. Close DB pool
      2. Close dedup service
    """
    logger.info("=" * 60)
    logger.info("🚀 Starting News Pipeline Server")
    logger.info("=" * 60)

    # ── Startup ──────────────────────────────────────────
    # 1. Database pool
    try:
        from app.db.pool import get_pool
        await get_pool()
        logger.info("✅ PostgreSQL connection pool ready")
    except Exception as e:
        logger.warning("⚠️  PostgreSQL unavailable: %s (continuing without DB)", e)

    # 2. Dedup service
    try:
        from app.services.dedup import get_dedup_service
        dedup = await get_dedup_service()
        backend_type = "Redis" if settings.use_redis else "In-Memory"
        logger.info("✅ Deduplication service ready (%s)", backend_type)
    except Exception as e:
        logger.warning("⚠️  Dedup service init failed: %s", e)

    # 3. Embedding model (lazy — first call will load it)
    logger.info("📦 Embedding model: %s (will lazy-load on first use)", settings.embedding_model)

    # 4. Compile the agent graph
    try:
        from app.agents.graph import get_compiled_graph
        await get_compiled_graph()
        logger.info("✅ LangGraph pipeline compiled")
    except Exception as e:
        logger.warning("⚠️  Graph compilation deferred: %s", e)

    logger.info("=" * 60)
    logger.info("🟢 Server ready — http://%s:%d", settings.host, settings.port)
    logger.info("📡 SSE stream: http://%s:%d/api/v1/stream", settings.host, settings.port)
    logger.info("📥 Ingest:     http://%s:%d/api/v1/ingest", settings.host, settings.port)
    logger.info("=" * 60)

    yield  # ← Application runs here

    # ── Shutdown ─────────────────────────────────────────
    logger.info("Shutting down...")

    try:
        from app.db.pool import close_pool
        await close_pool()
    except Exception:
        pass

    try:
        from app.services.dedup import close_dedup_service
        await close_dedup_service()
    except Exception:
        pass

    logger.info("Server stopped")


# ── Create Application ───────────────────────────────────

app = FastAPI(
    title="News Verification Pipeline",
    description="High-velocity streaming multi-agent news briefing & verification system",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS Middleware ──────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Mount API Routes ─────────────────────────────────────
from app.api.v1.router import router as v1_router
app.include_router(v1_router)


# ── Health Check ─────────────────────────────────────────
@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health_check() -> HealthResponse:
    """System health check endpoint."""
    services = {}

    # Check DB
    try:
        from app.db.pool import get_pool
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        services["postgresql"] = "healthy"
    except Exception:
        services["postgresql"] = "unavailable"

    # Check Redis
    if settings.use_redis:
        try:
            import redis.asyncio as aioredis
            r = aioredis.from_url(settings.redis_url)
            await r.ping()
            await r.close()
            services["redis"] = "healthy"
        except Exception:
            services["redis"] = "unavailable"
    else:
        services["redis"] = "disabled (in-memory mode)"

    # Check event bus
    services["event_bus"] = f"active_sessions={len(event_bus.active_sessions)}"

    overall = "healthy" if services.get("postgresql") == "healthy" else "degraded"

    return HealthResponse(status=overall, services=services)


# Import event bus for health check
from app.services.event_bus import event_bus
