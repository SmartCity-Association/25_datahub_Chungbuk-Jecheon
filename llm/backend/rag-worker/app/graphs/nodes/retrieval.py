"""Retrieval and rerank graph nodes."""

from __future__ import annotations

import math

from app.graphs.state import RagState
from app.telemetry import telemetry

_OBS_TOP_N = 10


def _bounded_hit_metadata(hits: list[dict], *, limit: int = _OBS_TOP_N) -> dict:
    """Return compact retrieval metadata safe for Langfuse dashboards."""
    top = hits[:limit]
    scores: list[float | None] = []
    for hit in top:
        score = hit.get("score")
        try:
            scores.append(round(float(score), 4))
        except (TypeError, ValueError):
            scores.append(None)
    return {
        "hit_count": len(hits),
        "retrieved_doc_ids": [h.get("document_id", "") for h in top],
        "retrieved_chunk_ids": [h.get("chunk_id", "") for h in top],
        "retrieval_scores": scores,
    }


def embed(state: RagState) -> RagState:
    """삽입된 embedder를 통해 Dense 질문 임베딩을 계산합니다."""
    from app.config import settings

    embedder = state["embedder"]
    with telemetry.span(
        "rag_worker.node.embed",
        metadata={
            "node": "embed",
            "question_length": len(state.get("question", "")),
            "embed_model": settings.openai_embed_model,
        },
    ):
        vector = embedder.embed(state["question"])
    return {"dense_vector": vector}


def retrieve(state: RagState) -> RagState:
    """런타임 설정에 따라 Hybrid 또는 Dense 검색을 분기합니다."""
    from app.config import settings

    retriever = state["retriever"]
    question = state["question"]
    dense_vector = state["dense_vector"]
    top_k = state.get("top_k", settings.retrieval_top_k)
    filters = state.get("filters")
    retrieval_options = state.get("retrieval_options") or {}
    offset = int(retrieval_options.get("offset", 0) or 0)
    page = retrieval_options.get("page")
    page_size = int(retrieval_options.get("page_size", top_k) or top_k)
    if page is not None:
        offset = max(int(page) - 1, 0) * page_size
        top_k = page_size
    else:
        top_k = int(retrieval_options.get("limit", top_k) or top_k)
    sort_by = retrieval_options.get("sort_by")
    sort_order = retrieval_options.get("sort_order")

    mode = settings.retrieval_mode.lower()
    with telemetry.span(
        "rag_worker.node.retrieve",
        metadata={
            "node": "retrieve",
            "mode": mode,
            "top_k": top_k,
            "filters_applied": bool(filters),
        },
    ):
        if mode == "hybrid":
            factory = state.get("sparse_embedder_factory")
            if factory is None:
                raise ValueError(
                    "sparse_embedder_factory must be provided in hybrid mode"
                )
            sparse = factory()
            indices, values = sparse.encode(question)
            hits = retriever.hybrid_search(
                dense_vector=dense_vector,
                sparse_indices=indices,
                sparse_values=values,
                top_k=top_k,
                prefetch_limit=settings.hybrid_prefetch_limit,
                rrf_k=settings.rrf_k,
                dense_weight=settings.rrf_dense_weight,
                sparse_weight=settings.rrf_sparse_weight,
                filters=filters,
                offset=offset,
                sort_by=sort_by,
                sort_order=sort_order,
            )
        elif mode == "dense":
            hits = retriever.search(
                dense_vector,
                top_k=top_k,
                filters=filters,
                offset=offset,
                sort_by=sort_by,
                sort_order=sort_order,
            )
        else:
            raise ValueError(
                f"Unknown retrieval_mode={settings.retrieval_mode!r}"
            )

    summary: dict = {"hit_count": len(hits), "mode": mode}
    if hits:
        sc0 = hits[0].get("score")
        if sc0 is not None:
            try:
                summary["top_hit_score"] = round(float(sc0), 4)
            except (TypeError, ValueError):
                pass
    telemetry.event(
        "rag_worker.retrieval.summary",
        metadata={**summary, **_bounded_hit_metadata(hits)},
    )

    emit = state.get("emit_phase")
    if emit is not None:
        rewrite = state.get("rewrite_count", 0)
        payload: dict = {"hit_count": len(hits)}
        if rewrite > 0:
            payload["retry"] = rewrite
        emit("retrieval", payload)

    return {"hits": hits}


def rerank(state: RagState) -> RagState:
    """검색 결과를 크로스 인코더로 재정렬합니다."""
    from app.config import settings

    reranker = state["reranker"]
    hits = state.get("hits", [])
    question = state["question"]
    top_n = settings.rerank_top_k

    with telemetry.span(
        "rag_worker.node.rerank",
        metadata={
            "node": "rerank",
            "candidate_count": len(hits),
            "top_n": top_n,
            "rerank_provider": settings.rerank_provider,
        },
        model=getattr(reranker, "model", None),
    ):
        reranked = reranker.rerank(question, hits, top_n=top_n)

    rsum: dict = {
        "candidate_count": len(hits),
        "kept": len(reranked),
    }
    if reranked:
        sc0 = reranked[0].get("score")
        if sc0 is not None:
            try:
                rsum["top_rerank_score"] = round(float(sc0), 4)
            except (TypeError, ValueError):
                pass
    rerank_meta = _bounded_hit_metadata(reranked)
    telemetry.event(
        "rag_worker.rerank.summary",
        metadata={
            **rsum,
            "rerank_scores": rerank_meta["retrieval_scores"],
            "reranked_doc_ids": rerank_meta["retrieved_doc_ids"],
            "reranked_chunk_ids": rerank_meta["retrieved_chunk_ids"],
        },
    )

    emit = state.get("emit_phase")
    if emit is not None:
        rewrite = state.get("rewrite_count", 0)
        payload: dict = {"kept": len(reranked)}
        if rewrite > 0:
            payload["retry"] = rewrite
        emit("rerank", payload)

    return {"reranked_hits": reranked, "hits": reranked}


def relevance_check(state: RagState) -> RagState:
    """리랭킹 점수가 기준 이상인 문서만 답변 근거로 유지합니다."""
    from app.config import settings

    hits = state.get("reranked_hits", state.get("hits")) or []
    relevant_hits = []
    for hit in hits:
        try:
            score = float(hit.get("score"))
        except (TypeError, ValueError):
            continue
        if math.isfinite(score) and score >= settings.relevance_threshold:
            relevant_hits.append(hit)

    # Keep the raw rerank snapshot for diagnostics; downstream nodes consume hits.
    return {"hits": relevant_hits, "relevance_ok": bool(relevant_hits)}
