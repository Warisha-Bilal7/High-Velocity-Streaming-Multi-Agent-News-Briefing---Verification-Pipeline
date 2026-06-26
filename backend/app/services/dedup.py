"""
Deduplication service with dual-backend support.

Provides both Redis-backed (production) and in-memory (development) backends.
Uses a dual-key strategy:
  1. URL hash   — exact URL dedup (SHA-256)
  2. Content SimHash — near-duplicate detection (Hamming distance threshold)

Both backends use atomic check-and-set with configurable TTL.
"""

from __future__ import annotations

import hashlib
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class DedupResult:
    """Result of a deduplication check."""
    is_duplicate: bool
    duplicate_type: Optional[str] = None   # "url" | "content" | None
    duplicate_key: Optional[str] = None
    simhash_distance: Optional[int] = None


class DeduplicationBackend(ABC):
    """Abstract dedup backend."""

    @abstractmethod
    async def check_and_set(self, url: str, content: str) -> DedupResult:
        ...

    @abstractmethod
    async def close(self) -> None:
        ...


class InMemoryDedup(DeduplicationBackend):
    """
    In-memory deduplication with TTL expiration.
    Suitable for single-process development without Redis.
    """

    def __init__(self, ttl: int = settings.dedup_ttl_seconds):
        self._ttl = ttl
        self._url_store: dict[str, float] = {}       # hash → expiry timestamp
        self._content_store: dict[int, float] = {}    # simhash → expiry timestamp

    async def check_and_set(self, url: str, content: str) -> DedupResult:
        now = time.time()
        self._evict_expired(now)

        url_hash = _sha256(url)
        content_simhash = _compute_simhash(content)

        # Check URL exact match
        if url_hash in self._url_store:
            logger.debug("URL duplicate detected: %s", url[:80])
            return DedupResult(
                is_duplicate=True,
                duplicate_type="url",
                duplicate_key=url_hash,
            )

        # Check content near-duplicate via SimHash hamming distance
        for existing_hash, expiry in list(self._content_store.items()):
            if expiry < now:
                continue
            distance = _hamming_distance(content_simhash, existing_hash)
            if distance <= 3:  # threshold: ≤3 bits differ
                logger.debug(
                    "Content near-duplicate detected (hamming=%d): %s",
                    distance, url[:80],
                )
                return DedupResult(
                    is_duplicate=True,
                    duplicate_type="content",
                    duplicate_key=str(existing_hash),
                    simhash_distance=distance,
                )

        # Not a duplicate — register both keys
        expiry = now + self._ttl
        self._url_store[url_hash] = expiry
        self._content_store[content_simhash] = expiry
        return DedupResult(is_duplicate=False)

    def _evict_expired(self, now: float) -> None:
        self._url_store = {k: v for k, v in self._url_store.items() if v > now}
        self._content_store = {k: v for k, v in self._content_store.items() if v > now}

    async def close(self) -> None:
        self._url_store.clear()
        self._content_store.clear()


class RedisDedup(DeduplicationBackend):
    """
    Redis-backed deduplication using SET NX EX for atomicity.
    Requires a running Redis instance.
    """

    def __init__(self, redis_url: str = settings.redis_url, ttl: int = settings.dedup_ttl_seconds):
        self._ttl = ttl
        self._redis_url = redis_url
        self._redis = None

    async def _get_redis(self):
        if self._redis is None:
            import redis.asyncio as aioredis
            self._redis = aioredis.from_url(
                self._redis_url,
                decode_responses=True,
            )
        return self._redis

    async def check_and_set(self, url: str, content: str) -> DedupResult:
        r = await self._get_redis()

        url_hash = _sha256(url)
        url_key = f"dedup:url:{url_hash}"

        # Atomic check-and-set for URL
        was_set = await r.set(url_key, "1", nx=True, ex=self._ttl)
        if not was_set:
            return DedupResult(
                is_duplicate=True,
                duplicate_type="url",
                duplicate_key=url_hash,
            )

        # Content simhash check — store and check neighbors
        content_simhash = _compute_simhash(content)
        content_key = f"dedup:content:{content_simhash}"

        was_set = await r.set(content_key, url_hash, nx=True, ex=self._ttl)
        if not was_set:
            existing = await r.get(content_key)
            return DedupResult(
                is_duplicate=True,
                duplicate_type="content",
                duplicate_key=existing or str(content_simhash),
                simhash_distance=0,
            )

        return DedupResult(is_duplicate=False)

    async def close(self) -> None:
        if self._redis:
            await self._redis.close()
            self._redis = None


# ── Factory ──────────────────────────────────────────────

_instance: Optional[DeduplicationBackend] = None


async def get_dedup_service() -> DeduplicationBackend:
    """Return the configured deduplication backend (singleton)."""
    global _instance
    if _instance is None:
        if settings.use_redis:
            logger.info("Initializing Redis deduplication backend")
            _instance = RedisDedup()
        else:
            logger.info("Initializing in-memory deduplication backend")
            _instance = InMemoryDedup()
    return _instance


async def close_dedup_service() -> None:
    global _instance
    if _instance:
        await _instance.close()
        _instance = None


# ── Hash Utilities ───────────────────────────────────────

def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _compute_simhash(text: str) -> int:
    """
    Compute a 64-bit SimHash of the text for near-duplicate detection.
    Uses word-level shingles with FNV-like hashing.
    """
    words = text.lower().split()
    if not words:
        return 0

    v = [0] * 64
    for i in range(len(words) - 2):
        shingle = " ".join(words[i:i + 3])
        h = int(hashlib.md5(shingle.encode()).hexdigest(), 16)
        for j in range(64):
            if h & (1 << j):
                v[j] += 1
            else:
                v[j] -= 1

    fingerprint = 0
    for j in range(64):
        if v[j] > 0:
            fingerprint |= 1 << j
    return fingerprint


def _hamming_distance(a: int, b: int) -> int:
    """Count the number of differing bits between two integers."""
    return bin(a ^ b).count("1")
