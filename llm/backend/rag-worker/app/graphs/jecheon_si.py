"""Jecheon-si (제천시) LangGraph profile.

The tenant shares the same agentic RAG topology as chungbuk-do:
rerank, relevance-based query rewrite, hallucination judging, and
regenerate loops all stay enabled while the prompt bundle remains
제천시-specific.
"""

from __future__ import annotations

from langgraph.graph.state import CompiledStateGraph

from app.graphs.base_nodes import build_agentic_graph
from app.graphs.checkpointer import get_checkpointer
from app.graphs.registry import register_graph
from app.prompts.jecheon_si import BUNDLE, TENANT_ID


def build_jecheon_graph() -> CompiledStateGraph:
    """Compile the jecheon-si graph with its own prompt bundle.

    Plan 017: wires the shared Redis checkpointer so jecheon-si also
    gets multi-turn context persistence. Questions use the same
    agentic RAG loop as chungbuk-do.
    """
    return build_agentic_graph(
        BUNDLE,
        checkpointer=get_checkpointer(),
    )


register_graph(TENANT_ID, build_jecheon_graph)
