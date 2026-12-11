"""Passthrough reranker (Plan 016 D-3).

``NoOpReranker`` returns the first ``top_n`` candidates in their
original order, preserving each candidate's retrieval score. It exists
for two use cases:

1. **Tests** — unit tests that exercise the agentic DAG without
   caring about the reranker's reordering behaviour. The
   deterministic passthrough keeps assertions crisp.
2. **Operational rollback** — ``RERANK_PROVIDER=noop`` keeps the
   agentic topology in place but makes the `rerank` node a no-op.
   Useful when the local reranker engine is unreachable and latency
   matters more than relevance quality.

Because the wire schema expects a relevance score, we deliberately do
NOT recompute the ``score`` here — the retrieval score from Plan 014
(RRF or dense cosine) is already meaningful and keeps the
``relevance_check`` threshold comparable to the local reranker's
output.
"""

from __future__ import annotations

from app.providers.reranker_base import RerankCandidate


class NoOpReranker:
    """Returns the first ``top_n`` candidates unchanged."""

    def rerank(
        self,
        query: str,  # noqa: ARG002 - kept for Protocol conformance
        candidates: list[RerankCandidate],
        *,
        top_n: int,
    ) -> list[RerankCandidate]:
        if top_n <= 0:
            return []
        return [dict(c) for c in candidates[:top_n]]  # type: ignore[misc]


__all__ = ["NoOpReranker"]
