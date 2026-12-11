"""Sparse-embedding provider protocol (Plan 014 D-1).

Hybrid retrieval needs a second, *sparse* encoder for each query so
Qdrant can run a BM25-style prefetch leg alongside the dense one. The
shape of that sparse vector is a pair of parallel lists — token
indices and their IDF-weighted values — which is also exactly what
``qdrant_client.http.models.SparseVector`` wants.

Keeping this a Protocol mirrors the dense :class:`EmbeddingProvider`
setup, so a future swap (e.g. ``kiwipiepy + rank_bm25`` for Korean
morphological BM25, or SPLADE) only needs a new concrete class plus
one factory arm in :mod:`app.providers`.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

# A sparse vector in Qdrant-compatible form: ``(indices, values)``.
# Indices are unbounded token ids; values are non-negative weights.
SparseVectorTuple = tuple[list[int], list[float]]


@runtime_checkable
class SparseEmbedder(Protocol):
    """Turns a piece of text into a ``(indices, values)`` sparse vector."""

    def encode(self, text: str) -> SparseVectorTuple: ...
