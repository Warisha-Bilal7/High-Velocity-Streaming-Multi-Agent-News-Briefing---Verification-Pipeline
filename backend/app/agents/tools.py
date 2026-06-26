"""
Agent tools — web search and knowledge base lookup.

All tools are free and require no API keys:
- DuckDuckGo Search: Free web search, no rate limits
- KB Lookup: pgvector similarity search against indexed articles
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import tool

logger = logging.getLogger(__name__)


@tool
async def web_search(query: str) -> str:
    """
    Search the web for information to verify a factual claim.
    Uses DuckDuckGo (free, no API key required).

    Args:
        query: The search query string.

    Returns:
        A string of concatenated search result snippets.
    """
    try:
        from duckduckgo_search import AsyncDDGS

        async with AsyncDDGS() as ddgs:
            results = []
            async for r in ddgs.atext(query, max_results=5):
                results.append(r)

            if not results:
                return f"No search results found for: {query}"

            formatted = []
            for r in results:
                formatted.append(
                    f"**{r.get('title', 'N/A')}**\n"
                    f"{r.get('body', 'No snippet')}\n"
                    f"Source: {r.get('href', 'N/A')}\n"
                )
            return "\n---\n".join(formatted)

    except Exception as e:
        logger.error("Web search failed for query '%s': %s", query, e)
        return f"Search error: {str(e)}"


@tool
async def knowledge_base_lookup(query: str) -> str:
    """
    Search the internal knowledge base (PostgreSQL + pgvector) for
    previously verified articles similar to the query.

    Args:
        query: The text to search for similar articles.

    Returns:
        A formatted string of similar articles from the database.
    """
    try:
        from app.services.embeddings import embed_text
        from app.db.repositories import ArticleRepository

        embedding = await embed_text(query)
        similar = await ArticleRepository.find_similar(
            embedding=embedding,
            limit=3,
            threshold=0.5,
        )

        if not similar:
            return "No similar articles found in the knowledge base."

        formatted = []
        for article in similar:
            formatted.append(
                f"**{article.get('title', 'Untitled')}** "
                f"(similarity: {article.get('similarity', 0):.2f})\n"
                f"{(article.get('cleaned_content', '') or '')[:500]}...\n"
                f"URL: {article.get('url', 'N/A')}"
            )
        return "\n---\n".join(formatted)

    except Exception as e:
        logger.error("KB lookup failed for query '%s': %s", query, e)
        return f"Knowledge base lookup error: {str(e)}"


# Collect all tools for binding to agents
FACT_CHECK_TOOLS = [web_search, knowledge_base_lookup]
