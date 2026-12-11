"""HTTP reranker backed by vLLM's Cohere-compatible ``/rerank`` endpoint.

``engines/reranker-engine.sh`` launches
``vllm.entrypoints.openai.api_server`` with ``--task score`` on port
8007, pointed at ``BAAI/bge-reranker-v2-m3``. vLLM in that mode
exposes a Cohere-compatible rerank endpoint that accepts

    POST /rerank {model, query, documents: [str], top_n}

and returns

    {"id": "...", "model": "...", "results": [{"index": i,
                                               "relevance_score": f}]}

:class:`LocalHttpReranker` is a thin sync wrapper around that endpoint.
We keep it deliberately provider-free (no ``langchain-community``
adapter) because the contract is trivial and a direct httpx client
keeps the failure surface at one place the Plan 013 retry safety
already knows how to handle.

The response key used for the score is resolved with a short fallback
chain (``relevance_score`` → ``score`` → ``value``) so the client
survives minor vLLM response-shape drift between releases.
"""

from __future__ import annotations

import httpx

from app.providers.reranker_base import RerankCandidate
from app.telemetry import telemetry


class LocalHttpReranker:
    """POSTs to ``{base_url}/rerank`` and remaps results onto the candidates."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout: int = 120,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout

    @property
    def model(self) -> str:
        return self._model

    @telemetry.observed(
        "rag_worker.provider.local_reranker_http",
        metadata=lambda self, query, candidates, *, top_n: {
            "candidate_count": len(candidates),
            "top_n": top_n,
        },
        model=lambda self, query, candidates, *, top_n: self.model,
    )
    def rerank(
        self,
        query: str,
        candidates: list[RerankCandidate],
        *,
        top_n: int,
    ) -> list[RerankCandidate]:
        if not candidates:
            return []

        documents = [c.get("content", "") for c in candidates]
        payload = {
            "model": self._model,
            "query": query,
            "documents": documents,
            "top_n": min(top_n, len(candidates)),
        }

        with httpx.Client(timeout=self._timeout) as client:
            resp = client.post(f"{self._base_url}/rerank", json=payload)
            resp.raise_for_status()
            body = resp.json()

        results = body.get("results") or []
        reranked = [
            _apply_result(candidates, item)
            for item in results
            if _is_valid_index(item.get("index"), len(candidates))
        ]

        # Defensive sort — vLLM already returns descending, but a
        # future engine version that breaks that invariant won't
        # silently corrupt wire ordering here.
        reranked.sort(key=lambda h: h.get("score", 0.0), reverse=True)
        return reranked[:top_n]


def _is_valid_index(idx: object, length: int) -> bool:
    return isinstance(idx, int) and 0 <= idx < length


def _apply_result(candidates: list[RerankCandidate], item: dict) -> RerankCandidate:
    """Copy the matched candidate and overwrite ``score`` with the reranker's."""
    idx = int(item["index"])
    score = _extract_score(item)
    out = dict(candidates[idx])
    out["score"] = score
    return out  # type: ignore[return-value]


def _extract_score(item: dict) -> float:
    """Pull the relevance float from whichever key the engine populated."""
    for key in _SCORE_KEYS:
        if key in item:
            try:
                return float(item[key])
            except (TypeError, ValueError):
                continue
    return 0.0


_SCORE_KEYS: tuple[str, ...] = ("relevance_score", "score", "value")


__all__ = ["LocalHttpReranker"]
