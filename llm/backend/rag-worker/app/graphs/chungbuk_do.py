"""Chungcheongbuk-do (충청북도청) LangGraph profile.

This tenant uses the shared agentic DAG: cross-encoder rerank,
query-rewrite retry, and LLM-as-judge hallucination gating on top of
the base retrieval/generation nodes.
"""

from __future__ import annotations

from langgraph.graph.state import CompiledStateGraph

from app.graphs.base_nodes import build_agentic_graph
from app.graphs.checkpointer import get_checkpointer
from app.graphs.registry import register_graph
from app.prompts.chungbuk_do import BUNDLE, TENANT_ID


def build_chungbuk_graph() -> CompiledStateGraph:
    """Compile the chungbuk-do agentic graph with its prompt bundle.

    Plan 017: ``get_checkpointer()`` is the lazy Redis-backed
    :class:`~app.graphs.checkpointer.RedisCheckpointSaver` singleton.
    Tests swap it out via
    :func:`app.graphs.checkpointer.set_checkpointer` + a call to
    :func:`app.graphs.clear_graph_cache` to force a rebuild.
    """
    return build_agentic_graph(BUNDLE, checkpointer=get_checkpointer())


register_graph(TENANT_ID, build_chungbuk_graph)
