"""
Data access layer — async repository pattern for PostgreSQL.

All queries use parameterized statements for safety and plan reuse.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

import asyncpg
import numpy as np

from app.db.pool import get_pool


class ArticleRepository:
    """CRUD operations for the articles table."""

    @staticmethod
    async def insert(
        *,
        url: str,
        title: str,
        raw_content: str,
        cleaned_content: Optional[str],
        source_type: str,
        embedding: Optional[np.ndarray],
        content_hash: str,
        simhash: Optional[int],
        entities: list[dict] | None = None,
    ) -> uuid.UUID:
        pool = await get_pool()
        row = await pool.fetchrow(
            """
            INSERT INTO articles
                (url, title, raw_content, cleaned_content, source_type,
                 embedding, content_hash, simhash, entities)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb)
            ON CONFLICT (url) DO UPDATE SET
                raw_content = EXCLUDED.raw_content,
                updated_at = NOW()
            RETURNING id
            """,
            url,
            title,
            raw_content,
            cleaned_content,
            source_type,
            embedding,
            content_hash,
            simhash,
            _jsonb(entities or []),
        )
        return row["id"]

    @staticmethod
    async def update_status(
        article_id: uuid.UUID,
        status: str,
        *,
        relevance_score: Optional[float] = None,
        factuality_score: Optional[float] = None,
    ) -> None:
        pool = await get_pool()
        await pool.execute(
            """
            UPDATE articles
            SET status = $2::article_status,
                relevance_score = COALESCE($3, relevance_score),
                factuality_score = COALESCE($4, factuality_score)
            WHERE id = $1
            """,
            article_id,
            status,
            relevance_score,
            factuality_score,
        )

    @staticmethod
    async def find_similar(
        embedding: np.ndarray,
        limit: int = 5,
        threshold: float = 0.8,
    ) -> list[dict[str, Any]]:
        """Find semantically similar articles using HNSW cosine search."""
        pool = await get_pool()
        rows = await pool.fetch(
            """
            SELECT id, url, title, cleaned_content,
                   1 - (embedding <=> $1) AS similarity
            FROM articles
            WHERE embedding IS NOT NULL
              AND status != 'filtered_out'
            ORDER BY embedding <=> $1
            LIMIT $2
            """,
            embedding,
            limit,
        )
        return [
            dict(r) for r in rows
            if r["similarity"] >= threshold
        ]

    @staticmethod
    async def get_by_id(article_id: uuid.UUID) -> Optional[dict]:
        pool = await get_pool()
        row = await pool.fetchrow(
            "SELECT * FROM articles WHERE id = $1", article_id
        )
        return dict(row) if row else None


class ClaimRepository:
    """CRUD operations for article_claims and verification_logs."""

    @staticmethod
    async def insert_claims(
        article_id: uuid.UUID,
        claims: list[dict],
    ) -> list[uuid.UUID]:
        pool = await get_pool()
        ids = []
        for claim in claims:
            row = await pool.fetchrow(
                """
                INSERT INTO article_claims (article_id, claim_text, claim_type, entities)
                VALUES ($1, $2, $3, $4::jsonb)
                RETURNING id
                """,
                article_id,
                claim["text"],
                claim.get("type", "assertion"),
                _jsonb(claim.get("entities", [])),
            )
            ids.append(row["id"])
        return ids

    @staticmethod
    async def insert_verification(
        claim_id: uuid.UUID,
        *,
        verdict: str,
        confidence: float,
        evidence: list[dict],
        search_queries: list[str],
        reasoning: str,
        latency_ms: int,
    ) -> uuid.UUID:
        pool = await get_pool()
        row = await pool.fetchrow(
            """
            INSERT INTO verification_logs
                (claim_id, verdict, confidence, evidence,
                 search_queries, reasoning, latency_ms)
            VALUES ($1, $2::verification_verdict, $3, $4::jsonb, $5::jsonb, $6, $7)
            RETURNING id
            """,
            claim_id,
            verdict,
            confidence,
            _jsonb(evidence),
            _jsonb(search_queries),
            reasoning,
            latency_ms,
        )
        return row["id"]


class AgentLogRepository:
    """Persists agent execution traces for observability."""

    @staticmethod
    async def log(
        *,
        session_id: str,
        article_id: Optional[uuid.UUID],
        agent: str,
        action: str,
        payload: dict | None = None,
        confidence: Optional[float] = None,
        duration_ms: Optional[int] = None,
        error: Optional[str] = None,
    ) -> uuid.UUID:
        pool = await get_pool()
        row = await pool.fetchrow(
            """
            INSERT INTO agent_logs
                (session_id, article_id, agent, action,
                 payload, confidence, duration_ms, error)
            VALUES ($1, $2, $3::agent_type, $4, $5::jsonb, $6, $7, $8)
            RETURNING id
            """,
            session_id,
            article_id,
            agent,
            action,
            _jsonb(payload or {}),
            confidence,
            duration_ms,
            error,
        )
        return row["id"]


class BriefingRepository:
    """CRUD operations for briefings."""

    @staticmethod
    async def insert(
        *,
        session_id: str,
        title: str,
        markdown_content: str,
        summary: Optional[str],
        overall_confidence: float,
        article_ids: list[uuid.UUID],
    ) -> uuid.UUID:
        pool = await get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """
                    INSERT INTO briefings
                        (session_id, title, markdown_content, summary,
                         overall_confidence, article_count)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    RETURNING id
                    """,
                    session_id,
                    title,
                    markdown_content,
                    summary,
                    overall_confidence,
                    len(article_ids),
                )
                briefing_id = row["id"]

                for rank, aid in enumerate(article_ids):
                    await conn.execute(
                        """
                        INSERT INTO briefing_sources (briefing_id, article_id, relevance_rank)
                        VALUES ($1, $2, $3)
                        """,
                        briefing_id,
                        aid,
                        rank,
                    )
        return briefing_id

    @staticmethod
    async def list_recent(limit: int = 20) -> list[dict]:
        pool = await get_pool()
        rows = await pool.fetch(
            """
            SELECT id, session_id, title, summary,
                   overall_confidence, article_count, created_at
            FROM briefings
            ORDER BY created_at DESC
            LIMIT $1
            """,
            limit,
        )
        return [dict(r) for r in rows]

    @staticmethod
    async def get_by_id(briefing_id: uuid.UUID) -> Optional[dict]:
        pool = await get_pool()
        row = await pool.fetchrow(
            "SELECT * FROM briefings WHERE id = $1", briefing_id
        )
        return dict(row) if row else None


# ── Helpers ──────────────────────────────────────────────

def _jsonb(obj: Any) -> str:
    """Serialize to JSON string for asyncpg $N::jsonb parameters."""
    import json
    return json.dumps(obj, default=str)
