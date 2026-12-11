"""Worker dispatch adapter for message routes."""

from __future__ import annotations

from typing import Any

from app.worker_client import (
    dispatch_rag_query as _dispatch_rag_query,
)
from app.worker_client import (
    dispatch_rag_query_stream as _dispatch_rag_query_stream,
)


def dispatch_rag_query(**kwargs: Any):
    """Dispatch a synchronous RAG query task.

    Kept as a thin adapter so route code does not import the worker client
    directly, while existing tests can still monkeypatch the route-level name.
    """
    return _dispatch_rag_query(**kwargs)


def dispatch_rag_query_stream(**kwargs: Any):
    """Dispatch a streaming RAG query task."""
    return _dispatch_rag_query_stream(**kwargs)
