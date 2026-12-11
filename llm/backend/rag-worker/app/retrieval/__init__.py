"""Retrieval layer (Plan 012 E / Plan 014).

Exposes :class:`QdrantRetriever` with both the dense-only
``search`` method (Plan 012 / Plan 013 rollback path) and the
Plan 014 ``hybrid_search`` that fuses a BM25 sparse leg with the
dense leg via Qdrant's server-side RRF.
"""

from app.retrieval.qdrant_retriever import (
    DENSE_VECTOR_NAME,
    SPARSE_VECTOR_NAME,
    QdrantRetriever,
)

__all__ = [
    "DENSE_VECTOR_NAME",
    "QdrantRetriever",
    "SPARSE_VECTOR_NAME",
]
