"""
Briefings endpoint — GET /api/v1/briefings

Provides read access to stored briefings for historical review.
"""

from __future__ import annotations

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.models.schemas import BriefingDetail, BriefingSummary

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/briefings", response_model=list[BriefingSummary])
async def list_briefings(
    limit: int = Query(default=20, ge=1, le=100),
) -> list[BriefingSummary]:
    """List recent briefings, ordered by creation date (newest first)."""
    try:
        from app.db.repositories import BriefingRepository
        rows = await BriefingRepository.list_recent(limit=limit)
        return [BriefingSummary(**row) for row in rows]
    except Exception as e:
        logger.error("Failed to list briefings: %s", e)
        raise HTTPException(status_code=500, detail="Failed to retrieve briefings")


@router.get("/briefings/{briefing_id}", response_model=BriefingDetail)
async def get_briefing(briefing_id: UUID) -> BriefingDetail:
    """Retrieve a specific briefing by ID."""
    try:
        from app.db.repositories import BriefingRepository
        row = await BriefingRepository.get_by_id(briefing_id)
        if not row:
            raise HTTPException(status_code=404, detail="Briefing not found")
        return BriefingDetail(**row)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get briefing %s: %s", briefing_id, e)
        raise HTTPException(status_code=500, detail="Failed to retrieve briefing")
