"""
API v1 router — aggregates all v1 endpoint routers.
"""

from fastapi import APIRouter

from app.api.v1.ingest import router as ingest_router
from app.api.v1.stream import router as stream_router
from app.api.v1.briefings import router as briefings_router

router = APIRouter(prefix="/api/v1", tags=["v1"])

router.include_router(ingest_router)
router.include_router(stream_router)
router.include_router(briefings_router)
