"""Tenant → LangGraph registry (Plan 015).

The contract deliberately mirrors :mod:`app.prompts.base`: each
tenant module registers a *factory* (no-arg callable that builds
and compiles a ``StateGraph``) at import time, and ``get_graph``
is the single consumer. The factory indirection matters because

1. ``StateGraph.compile()`` is expensive enough that we want it to
   run at most once per tenant per worker process, and
2. tests need a way to force a rebuild after monkey-patching a
   node — :func:`clear_graph_cache` drains the memoisation.

``get_graph`` raises :class:`ValueError` on unknown tenant ids so a
misconfigured ``TENANT_ID`` surfaces at worker boot instead of at
the first ``rag.query`` dispatch.
"""

from __future__ import annotations

from collections.abc import Callable

from langgraph.graph.state import CompiledStateGraph

#: Tenant id → graph factory. Populated by ``register_graph`` during
#: the eager tenant imports in :mod:`app.graphs.__init__`.
GRAPHS: dict[str, Callable[[], CompiledStateGraph]] = {}

#: Tenant id → compiled graph. Filled lazily on first ``get_graph``
#: lookup; cleared by :func:`clear_graph_cache` (tests only).
_COMPILED: dict[str, CompiledStateGraph] = {}


def register_graph(
    tenant_id: str, factory: Callable[[], CompiledStateGraph]
) -> None:
    """Register ``factory`` under ``tenant_id``.

    Overwrite-on-conflict so tests that swap in a ``FakeGraph``
    factory don't need to thread an un-register step first.
    """
    GRAPHS[tenant_id] = factory
    # Invalidate any previously memoised graph under this id — next
    # ``get_graph`` call will rebuild via the new factory.
    _COMPILED.pop(tenant_id, None)


def get_graph(tenant_id: str) -> CompiledStateGraph:
    """Return (or lazily build) the compiled graph for ``tenant_id``.

    The returned object is shared across callers; nodes in this
    codebase are all pure-with-side-effects-via-hooks so sharing is
    safe. If a tenant ever needs per-invocation mutable state beyond
    what ``RagState`` carries, that tenant's factory should return a
    fresh compile instead of caching.
    """
    if tenant_id not in GRAPHS:
        known = sorted(GRAPHS) or ["(none registered)"]
        raise ValueError(
            f"No graph registered for tenant_id={tenant_id!r}; "
            f"known tenants: {known}"
        )
    compiled = _COMPILED.get(tenant_id)
    if compiled is None:
        compiled = GRAPHS[tenant_id]()
        _COMPILED[tenant_id] = compiled
    return compiled


def list_tenants() -> list[str]:
    """Snapshot of the currently registered tenant ids (sorted)."""
    return sorted(GRAPHS)


def clear_graph_cache() -> None:
    """Drop every compiled graph. Tests only; production never calls."""
    _COMPILED.clear()
