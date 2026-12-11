"""Reranker provider protocol (Plan 016 D-1).

``RerankProvider`` sits alongside :class:`EmbeddingProvider` and
:class:`LLMProvider` as the third runtime swap-point the RAG pipeline
depends on. The method takes a retrieved candidate list and returns a
**reordered, possibly truncated** list in which each dict's ``score``
field has been overwritten with the reranker's relevance estimate
(higher = more relevant).

Three implementations ship in Plan 016:

* :class:`LocalHttpReranker` — the production path; POSTs to the
  Cohere-compatible ``/rerank`` endpoint exposed by the vLLM server
  started via ``engines/reranker-engine.sh`` (BGE-Reranker-v2-m3 on
  port 8007).
* :class:`OpenAILLMReranker` — LLM-as-judge fallback for dev setups
  where only an OpenAI key is available. Significantly slower and
  costlier per call but keeps the agentic DAG functional end-to-end.
* :class:`NoOpReranker` — passthrough that returns the first ``top_n``
  candidates in their original order. Used by tests and by the
  ``RERANK_PROVIDER=noop`` operational rollback that reduces Plan 016
  to Plan 015 behaviour without code changes.

Candidate dicts MUST carry the same keys that
:func:`app.retrieval.qdrant_retriever._project_points` produces —
``document_id``, ``document_title``, ``content``, ``score`` — so
downstream wire projection (``_build_sources`` in
``app.graphs.base_nodes``) continues to work unchanged.
"""

from __future__ import annotations

from typing import Protocol, TypedDict, runtime_checkable


class RerankCandidate(TypedDict, total=False):
    """Shape the reranker accepts and returns.

    Extra keys (added by a future ``pack`` overhaul, Plan 018 citation
    annotations, …) pass through untouched — the reranker only reads
    ``content`` for scoring and only writes ``score``.
    """

    document_id: str
    document_title: str
    content: str
    score: float


@runtime_checkable
class RerankProvider(Protocol):
    """Reorder and truncate a candidate list by cross-encoder relevance.

    Contract:

    * The returned list has length ``min(top_n, len(candidates))``.
    * Order is strictly descending by ``score`` (the reranker's
      relevance estimate).
    * Each returned dict is a copy of the matching input candidate
      with its ``score`` field overwritten; no other field is touched
      so citations / payload extras survive.
    * Implementations MUST be deterministic for a given ``query``
      + ``candidates`` pair so tests can assert on ordering without
      needing to stub randomness.
    """

    def rerank(
        self,
        query: str,
        candidates: list[RerankCandidate],
        *,
        top_n: int,
    ) -> list[RerankCandidate]: ...


__all__ = ["RerankCandidate", "RerankProvider"]
