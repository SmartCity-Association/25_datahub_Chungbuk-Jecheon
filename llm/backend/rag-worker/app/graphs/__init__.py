"""LangGraph tenant registry (Plan 015 Phase C).

Importing this package is enough to populate ``GRAPHS`` with every
known tenant — each module under ``app.graphs.<tenant>`` calls
:func:`register_graph` at import time.

The public surface is intentionally tiny::

    from app.graphs import get_graph
    graph = get_graph(settings.tenant_id)
    final_state = graph.invoke(initial_state)

Adding a new tenant is a three-line change (``app/graphs/<tenant>.py``
with a build function + ``register_graph`` call, plus one import
here and one ``PromptBundle`` in :mod:`app.prompts`). The existing
call sites in ``app.tasks.query`` do not need to change.
"""

from __future__ import annotations

# Eager tenant imports — side effects populate ``GRAPHS`` / ``PROMPTS``.
from app.graphs import chungbuk_do as _chungbuk_do  # noqa: F401
from app.graphs import jecheon_si as _jecheon_si  # noqa: F401

from app.graphs.base_nodes import (
    AGENTIC_NODES,
    analyze,
    build_agentic_graph,
    embed,
    finalize,
    generate,
    pack,
    persist_turn,
    retrieve,
)
from app.graphs.checkpointer import (
    DropFieldsSerde,
    RedisCheckpointSaver,
    get_checkpointer,
    reset_checkpointer,
    set_checkpointer,
)
from app.graphs.registry import (
    GRAPHS,
    clear_graph_cache,
    get_graph,
    list_tenants,
    register_graph,
)
from app.graphs.state import PhaseEmitter, RagState, TokenEmitter

__all__ = [
    "DropFieldsSerde",
    "GRAPHS",
    "AGENTIC_NODES",
    "PhaseEmitter",
    "RagState",
    "RedisCheckpointSaver",
    "TokenEmitter",
    "analyze",
    "build_agentic_graph",
    "clear_graph_cache",
    "embed",
    "finalize",
    "generate",
    "get_checkpointer",
    "get_graph",
    "list_tenants",
    "pack",
    "persist_turn",
    "register_graph",
    "reset_checkpointer",
    "retrieve",
    "set_checkpointer",
]
