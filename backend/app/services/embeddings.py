"""
Local embedding service using HuggingFace sentence-transformers.

Uses all-MiniLM-L6-v2 (384 dimensions) — runs entirely on CPU,
no API key or external service required.
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)

_embeddings = None


def get_embedding_model():
    """Lazy-load the HuggingFace embedding model (singleton)."""
    global _embeddings
    if _embeddings is None:
        logger.info("Loading embedding model: %s", settings.embedding_model)
        from langchain_huggingface import HuggingFaceEmbeddings
        _embeddings = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        logger.info("Embedding model loaded (dim=%d)", settings.embedding_dimension)
    return _embeddings


async def embed_text(text: str) -> np.ndarray:
    """Generate a normalized embedding vector for the given text."""
    model = get_embedding_model()
    # HuggingFaceEmbeddings.embed_query is sync — run in thread
    import asyncio
    loop = asyncio.get_event_loop()
    vector = await loop.run_in_executor(None, model.embed_query, text)
    return np.array(vector, dtype=np.float32)


async def embed_texts(texts: list[str]) -> list[np.ndarray]:
    """Batch embed multiple texts."""
    model = get_embedding_model()
    import asyncio
    loop = asyncio.get_event_loop()
    vectors = await loop.run_in_executor(None, model.embed_documents, texts)
    return [np.array(v, dtype=np.float32) for v in vectors]


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two vectors."""
    dot = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(dot / (norm_a * norm_b))
