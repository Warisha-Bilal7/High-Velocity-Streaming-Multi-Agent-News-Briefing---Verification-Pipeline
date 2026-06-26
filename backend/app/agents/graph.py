"""
LangGraph StateGraph assembly — the pipeline topology.

Builds and compiles the supervisor-router multi-agent graph:
  START → supervisor → conditional_edge → {filter, fact_check, synthesize, END}
  filter → supervisor
  fact_check → supervisor
  synthesize → supervisor → END

Supports both Redis (production) and in-memory (development) checkpointers.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any, Optional

from langchain_core.messages import BaseMessage
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from app.agents.supervisor import supervisor_node, route_decision
from app.agents.filter_agent import filter_node
from app.agents.fact_checker import fact_check_node
from app.agents.synthesis_agent import synthesis_node
from app.config import settings

logger = logging.getLogger(__name__)


# ── State Schema (TypedDict-style for LangGraph) ────────

class GraphState(dict):
    """
    The pipeline state schema used by the StateGraph.
    All agent nodes read/write fields on this dict.
    """
    pass


# Annotated state schema for LangGraph
STATE_ANNOTATIONS = {
    "messages": Annotated[list[BaseMessage], add_messages],
    "next_agent": str,
    "iteration_count": int,
    "raw_payload": dict,
    "is_relevant": bool,
    "relevance_score": float,
    "claims": list,
    "verification_results": list,
    "factuality_score": float,
    "briefing_markdown": str,
    "sources_used": list,
    "session_id": str,
    "article_id": str,
    "error": str,
}


def build_graph() -> StateGraph:
    """
    Build the multi-agent pipeline StateGraph.

    Topology:
        supervisor ──→ filter ──→ supervisor
                   ──→ fact_check ──→ supervisor
                   ──→ synthesize ──→ supervisor
                   ──→ END

    Returns:
        An uncompiled StateGraph ready for .compile()
    """
    from typing import TypedDict

    # Define state schema as TypedDict for LangGraph
    class PipelineGraphState(TypedDict):
        messages: Annotated[list[BaseMessage], add_messages]
        next_agent: str
        iteration_count: int
        raw_payload: dict
        is_relevant: bool
        relevance_score: float
        claims: list
        verification_results: list
        factuality_score: float
        briefing_markdown: str
        sources_used: list
        session_id: str
        article_id: str
        error: str

    graph = StateGraph(PipelineGraphState)

    # ── Add nodes ────────────────────────────────────
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("filter", filter_node)
    graph.add_node("fact_check", fact_check_node)
    graph.add_node("synthesize", synthesis_node)

    # ── Entry point ──────────────────────────────────
    graph.set_entry_point("supervisor")

    # ── Conditional edges from supervisor ────────────
    graph.add_conditional_edges(
        "supervisor",
        route_decision,
        {
            "filter": "filter",
            "fact_check": "fact_check",
            "synthesize": "synthesize",
            "FINISH": END,
        },
    )

    # ── Worker → Supervisor return edges ─────────────
    graph.add_edge("filter", "supervisor")
    graph.add_edge("fact_check", "supervisor")
    graph.add_edge("synthesize", "supervisor")

    logger.info("Pipeline graph built: supervisor → {filter, fact_check, synthesize}")
    return graph


async def get_compiled_graph():
    """
    Compile the graph with the appropriate checkpointer.

    Uses Redis AsyncRedisSaver if USE_REDIS=true,
    otherwise falls back to in-memory MemorySaver.
    """
    graph = build_graph()

    if settings.use_redis:
        try:
            from langgraph.checkpoint.redis.aio import AsyncRedisSaver

            checkpointer = AsyncRedisSaver(settings.redis_url)
            compiled = graph.compile(checkpointer=checkpointer)
            logger.info("Graph compiled with Redis checkpointer")
            return compiled
        except Exception as e:
            logger.warning(
                "Redis checkpointer unavailable (%s), falling back to MemorySaver", e
            )

    # Fallback: in-memory checkpointer
    from langgraph.checkpoint.memory import MemorySaver

    checkpointer = MemorySaver()
    compiled = graph.compile(checkpointer=checkpointer)
    logger.info("Graph compiled with in-memory MemorySaver")
    return compiled
