"""RAG query processing tasks.

Handles both synchronous (full JSON response) and streaming (Redis
Streams) query flows through the LangGraph-powered RAG pipeline::

    analyze -> embed -> retrieve -> pack -> generate -> finalize

Plan 015 moved the pipeline body from an inline ``embed → retrieve →
generate`` sequence into a tenant-aware ``CompiledStateGraph``
obtained from :func:`app.graphs.get_graph`. The Celery task layer
now does three things:

1. Resolve the tenant's compiled graph once per call
   (``get_graph(settings.tenant_id)`` — cheap, memoised).
2. Collect the provider instances via the same ``get_embedder``/
   ``get_llm``/``_get_retriever``/``get_sparse_embedder`` factories
   as before and inject them into the initial state. Keeping the
   factories at module scope preserves the monkey-patch seam that
   every ``test_query_tasks.py`` test relies on.
3. Wire up streaming hooks (``emit_phase`` / ``emit_token``) when we
   are the stream task, or leave them ``None`` for the sync task.
   The graph nodes null-check the hooks and route through
   ``llm.chat`` vs ``llm.stream_chat`` accordingly.

Wire compat (Plan 011 §5 Q2 / Q9): the existing event types
``token / sources / follow_up / metadata / error / done`` keep their
identical ordering for downstream consumers. Plan 015 only adds the
``phase`` event type, which chat-api's ``_accumulate_into`` silently
ignores. Terminal events (``sources``, ``follow_up``, ``metadata``,
``done``) continue to be XADDed from the task layer *after*
``graph.invoke`` returns so that the retry safety guarantees of Plan
013 (QT11~15) apply to the final-flush window unchanged.

Plan 013 retry safety (QT11~15) is inherited as-is: a node raising
inside ``graph.invoke`` propagates cleanly out of the call, lands in
the same ``except Exception`` branch, and re-enters ``self.retry``
or the terminal ``error+done`` flush depending on
``self.request.retries``.

Plan 012 originally rewired the module onto the provider abstraction;
Plan 013 retired the search-engine sidecar; Plan 014 wired in hybrid
BM25 + dense retrieval. All three remain intact — the retrieval-mode
dispatch simply moved into :func:`app.graphs.base_nodes.retrieve`.

The ``rag.ping_stream`` smoke-test in :mod:`app.tasks.health` is
intentionally NOT migrated — it preserves the original race so we
can keep regression-testing the failure mode end-to-end (Plan 009
D-9).
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any
from uuid import UUID

import redis as sync_redis
from celery.exceptions import Retry
from common.kpi_events import infer_kpi_event_type, validate_kpi_event_type
from common.logging import get_logger
from common.privacy import redact_exception, redact_pii, redact_text

from app.celery_app import celery
from app.config import settings
from app.graphs import get_graph
from app.prompts.provider import (
    LangfusePromptProvider,
    LocalPromptProvider,
    PromptProvider,
)
from app.providers import (
    get_embedder,
    get_input_guard,
    get_llm,
    get_reranker,
    get_sparse_embedder,
)
from app.retrieval import QdrantRetriever
from app.retrieval.qdrant_retriever import _normalise_sort, reject_retired_metadata_filters
from app.tasks.persistence import (
    classify_error,
    persist_completed_assistant,
    persist_failed_assistant,
)
from app.telemetry import telemetry
from app.utils.rich_response import build_rich_response

logger = get_logger(__name__)

_PROMPT_PROVIDER: PromptProvider | None = None
_PROMPT_PROVIDER_CACHE_KEY: tuple[Any, ...] | None = None
_SETTLEMENT_HINTS = ("정착", "정주", "이주", "전입", "귀농", "귀촌")
_SETTLEMENT_CONTEXT_HINTS = ("지원", "정책", "혜택", "사업", "정보", "받을 수", "받을수")
_RECOMMENDATION_EXPLANATION_HINTS = ("추천 결과", "추천 설명", "추천 이유", "설명")
_TOURISM_HINTS = ("관광", "여행", "축제", "명소", "가볼만", "가 볼만")
_RECOMMENDATION_HINTS = ("추천", "코스", "일정")

_FILTERABLE_METADATA_FIELDS: frozenset[str] = frozenset(
    {
        "chunk_id",
        "document_id",
        "document_title",
        "chunk_index",
        "source_type",
        "page_numbers",
        "section_title",
        "section_path",
        "article_number",
        "is_table",
        "keywords",
        "organization_code",
        "data_source_id",
        "data_source_type",
        "structure_type",
        "has_numerical_data",
        "checksum",
        "parser",
        "object_key",
    }
)
_ACCESS_SCOPE_MODES = {"role", "conversation_only"}
_ADMIN_ROLES = frozenset({"admin", "super_admin"})
_SERVER_CONTROLLED_FILTER_FIELDS = frozenset(
    {"tenant_id", "search_active", "access_scope", "is_conversation", "conversation_id"}
)


def _get_redis() -> sync_redis.Redis:
    return sync_redis.Redis.from_url(settings.redis_url, decode_responses=True)


def _get_retriever() -> QdrantRetriever:
    """Factory wrapper so tests can monkey-patch a fake without touching Qdrant."""
    return QdrantRetriever(
        host=settings.qdrant_host,
        port=settings.qdrant_port,
        collection=settings.qdrant_collection,
    )


def _prompt_provider_cache_key() -> tuple[Any, ...]:
    """provider 설정이 바뀌면 캐시를 새로 만들기 위한 키."""
    return (
        settings.prompt_provider,
        settings.langfuse_prompt_enabled,
        settings.langfuse_url,
        settings.langfuse_public_key,
        bool(settings.langfuse_secret_key),
        settings.langfuse_prompt_prefix,
        settings.langfuse_prompt_cache_ttl_sec,
        settings.langfuse_prompt_max_retries,
        settings.langfuse_prompt_fetch_timeout_sec,
        settings.langfuse_prompt_fallback_enabled,
    )


def get_prompt_provider() -> PromptProvider:
    """설정에 맞는 프롬프트 provider를 반환한다."""
    global _PROMPT_PROVIDER, _PROMPT_PROVIDER_CACHE_KEY

    cache_key = _prompt_provider_cache_key()
    if _PROMPT_PROVIDER is not None and _PROMPT_PROVIDER_CACHE_KEY == cache_key:
        return _PROMPT_PROVIDER

    mode = settings.prompt_provider
    if mode == "auto":
        has_langfuse = bool(
            settings.langfuse_prompt_enabled
            and settings.langfuse_url
            and settings.langfuse_public_key
            and settings.langfuse_secret_key
        )
        mode = "langfuse" if has_langfuse else "local"

    if mode == "langfuse":
        provider: PromptProvider = LangfusePromptProvider.from_settings(settings)
    else:
        provider = LocalPromptProvider(
            source="local",
            prompt_prefix=settings.langfuse_prompt_prefix,
        )

    _PROMPT_PROVIDER = provider
    _PROMPT_PROVIDER_CACHE_KEY = cache_key
    return provider


def _build_config(session_id: str | None, task_id: str) -> dict:
    """Plan 017 — build the ``RunnableConfig`` for ``graph.invoke``.

    LangGraph keys checkpoints off ``config["configurable"]["thread_id"]``
    and *requires* one whenever a checkpointer is bound to the graph
    (which, post Plan 017, is always the case). We map the chat-api
    ``session_id`` (= ``conversation_id``) 1:1 onto ``thread_id`` so
    every turn in the same conversation sees prior history.

    Anonymous / legacy callers pass ``session_id=None``. Rather than
    refuse to invoke, we fall back to the Celery task id — the invoke
    still succeeds, and the checkpointer just writes ephemeral keys
    under that one-shot thread (which TTL out on their own because the
    task id never repeats). In other words: anonymous sessions are
    effectively "one-turn" threads, which is the correct semantic for
    a call that has no persistent conversation to remember.

    Keeping the ``checkpoint_id`` unset ensures each invoke reads the
    **latest** snapshot for the thread — we never resume from an older
    revision. That preserves Plan 013's "same-turn retry is a fresh
    run" semantics (see Plan 017 D-8).
    """
    thread_id = session_id or f"anon-{task_id}"
    return {"configurable": {"thread_id": thread_id}}


def _attach_langfuse_callbacks(config: dict, trace_context: dict | None) -> dict:
    """Attach LangChain/LangGraph callbacks without disturbing thread_id."""
    callbacks = telemetry.get_langchain_callbacks()
    if not callbacks:
        return config
    enriched = dict(config)
    enriched["callbacks"] = callbacks
    metadata = dict(enriched.get("metadata") or {})
    if trace_context:
        for key in (
            "trace_id",
            "upstream_trace_id",
            "run_id",
            "stream_id",
            "conversation_id",
        ):
            if trace_context.get(key):
                metadata[key] = trace_context[key]
    if metadata:
        enriched["metadata"] = metadata
    return enriched


def _langfuse_run_metadata(
    *,
    session_id: str | None,
    run_id: str | None = None,
    trace_context: dict | None = None,
) -> dict[str, Any]:
    """Stable, low-cardinality metadata shared by all RAG worker traces."""
    trace_context = trace_context or {}
    metadata: dict[str, Any] = {
        "tenant_id": settings.tenant_id,
        "conversation_id": trace_context.get("conversation_id") or session_id,
        "session_id": session_id,
        "run_id": run_id or trace_context.get("run_id"),
        "stream_id": trace_context.get("stream_id"),
        "upstream_trace_id": trace_context.get("upstream_trace_id") or trace_context.get("trace_id"),
        "prompt_version": settings.prompt_version,
        "prompt_provider": settings.prompt_provider,
        "prompt_label": settings.langfuse_prompt_label,
        "rag_workflow_version": settings.rag_workflow_version,
        "retrieval_mode": settings.retrieval_mode,
        "sparse_provider": settings.sparse_provider,
        "rerank_provider": settings.rerank_provider,
        "model_name": settings.openai_chat_model,
        "embedding_model": settings.openai_embed_model,
        "reranker_model": settings.reranker_model,
    }
    return {k: v for k, v in metadata.items() if v is not None}


def _prompt_metadata_from_state(final_state: dict) -> dict[str, Any]:
    """final_state에 들어있는 프롬프트 로딩 정보를 메타데이터로 변환한다."""
    prompts = final_state.get("prompts")
    to_metadata = getattr(prompts, "to_metadata", None)
    if not callable(to_metadata):
        return {}
    metadata = to_metadata()
    return {k: v for k, v in metadata.items() if v is not None}


def _xadd(
    r: sync_redis.Redis,
    stream_key: str,
    event_type: str,
    data: Any = None,
) -> str:
    """XADD a single event to ``stream_key`` with ``MAXLEN ~ N`` trimming.

    Returns the entry id assigned by Redis. Plan 009 D-7: the
    ``approximate=True`` flag (Redis ``MAXLEN ~ N``) trades exact
    bound for ~10x throughput and is the right call for SSE event
    streams where a small overshoot is harmless.
    """
    payload = json.dumps(redact_pii(data), ensure_ascii=False)
    return r.xadd(
        stream_key,
        {"type": event_type, "data": payload},
        maxlen=settings.stream_maxlen,
        approximate=True,
    )


def _telemetry_pipeline_summary(final_state: dict, elapsed_ms: int) -> None:
    """Bounded Langfuse event for end-to-end RAG quality dashboards."""
    hits = final_state.get("hits") or []
    sources = final_state.get("sources") or []
    follow = final_state.get("follow_up_questions") or []
    meta: dict[str, Any] = {
        "processing_time_ms": min(elapsed_ms, 3_600_000),
        "prompt_version": settings.prompt_version,
        "rag_workflow_version": settings.rag_workflow_version,
        "rewrite_count": int(final_state.get("rewrite_count", 0)),
        "regenerate_count": int(final_state.get("regenerate_count", 0)),
        "hit_count": min(len(hits), 50_000),
        "source_count": min(len(sources), 10_000),
        "follow_up_count": min(len(follow), 100),
        "retrieval_mode": settings.retrieval_mode,
        "sparse_provider": settings.sparse_provider,
        "rerank_provider": settings.rerank_provider,
    }
    meta.update(_prompt_metadata_from_state(final_state))
    if "hallucination_score" in final_state:
        try:
            meta["hallucination_score"] = round(
                float(final_state["hallucination_score"]),
                4,
            )
        except (TypeError, ValueError):
            pass
    top = hits[0] if hits else None
    if isinstance(top, dict) and top.get("score") is not None:
        try:
            meta["top_hit_score"] = round(float(top["score"]), 4)
        except (TypeError, ValueError):
            pass
    telemetry.event("rag_worker.pipeline.summary", metadata=meta)


def _trace_id_from_context(trace_context: dict | None) -> str | None:
    if not trace_context:
        return None
    raw = trace_context.get("trace_id") or trace_context.get("upstream_trace_id")
    return str(raw).strip() if raw else None


def _float_or_none(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _telemetry_quality_scores(final_state: dict, trace_context: dict | None) -> None:
    """Promote stable RAG quality signals from events into Langfuse scores."""
    trace_id = _trace_id_from_context(trace_context)
    hits = final_state.get("hits") or []
    reranked_hits = final_state.get("reranked_hits") or []

    telemetry.score(
        "retrieval_hit",
        value=1.0 if hits else 0.0,
        trace_id=trace_id,
        metadata={"hit_count": min(len(hits), 50_000)},
    )

    top_hit = hits[0] if hits else None
    if isinstance(top_hit, dict):
        top_hit_score = _float_or_none(top_hit.get("score"))
        if top_hit_score is not None:
            telemetry.score(
                "retrieval_top_score",
                value=top_hit_score,
                trace_id=trace_id,
            )

    top_rerank = reranked_hits[0] if reranked_hits else top_hit
    if isinstance(top_rerank, dict):
        relevance = _float_or_none(top_rerank.get("score"))
        if relevance is not None:
            telemetry.score(
                "relevance",
                value=relevance,
                trace_id=trace_id,
                metadata={
                    "relevance_ok": bool(final_state.get("relevance_ok", False)),
                },
            )

    faithfulness = _float_or_none(final_state.get("hallucination_score"))
    if faithfulness is not None:
        telemetry.score(
            "faithfulness",
            value=faithfulness,
            trace_id=trace_id,
            metadata={
                "passed": bool(final_state.get("hallucination_ok", False)),
                "threshold": settings.hallucination_threshold,
            },
        )

    telemetry.score("answer_completed", value=1.0, trace_id=trace_id)


def _telemetry_answer_failed_score(
    trace_context: dict | None,
    *,
    error_type: str,
    error_stage: str | None = None,
) -> None:
    metadata = {"error_type": error_type}
    if error_stage:
        metadata["error_stage"] = error_stage
    telemetry.score(
        "answer_completed",
        value=0.0,
        trace_id=_trace_id_from_context(trace_context),
        metadata=metadata,
    )


def _build_metadata(
    final_state: dict,
    llm_instance: Any,
    elapsed_ms: float,
    trace_context: dict | None = None,
) -> dict:
    """Project the final state + timing into the wire ``metadata`` dict.

    Plan 016 adds three optional fields on top of the Plan 015 pair
    (``processing_time_ms`` / ``model_version``):

    * ``rewrite_count`` — 0 when no rewrite fired, 1 when the
      agentic DAG's rewrite branch ran once.
    * ``regenerate_count`` — same for the hallucination regenerate
      branch.
    * ``hallucination_score`` — the LLM-as-judge score so ops can
      eyeball grounding quality from the metadata table.

    These are JSONB on the chat-api side (``assistant.metadata``),
    so adding new keys needs no schema change (Plan 011 §5 Q9).
    """
    metadata: dict = {
        "quality_schema_version": 1,
        "processing_time_ms": elapsed_ms,
        "model_version": getattr(llm_instance, "model", settings.openai_chat_model),
        "tenant_id": final_state.get("tenant_id"),
        "organization_code": final_state.get("organization_code") or final_state.get("tenant_id"),
        "rag_workflow_version": settings.rag_workflow_version,
        "is_fallback": bool(final_state.get("is_fallback", False)),
        "is_blocked": bool(final_state.get("is_blocked", False)),
        "answer_empty": not str(final_state.get("answer") or "").strip(),
        "rewrite_count": int(final_state.get("rewrite_count", 0)),
        "regenerate_count": int(final_state.get("regenerate_count", 0)),
    }
    trace_id = _trace_id_from_context(trace_context)
    if trace_id:
        metadata["langfuse_trace_id"] = trace_id
    if "intent_type" in final_state:
        metadata["intent_type"] = final_state.get("intent_type")
    if (final_state.get("intent") or "").lower() == "nl2sql" or final_state.get("nl2sql_rag_fallback"):
        dataset = final_state.get("matched_dataset") or {}
        nl2sql_metadata = {
            "status": final_state.get("nl2sql_status") or "unknown",
            "reason": final_state.get("nl2sql_reason") or None,
            "document_title": dataset.get("document_title"),
            # nl2sql (CSV dataset) or datamart (external table); shows which data answered.
            "data_source_type": dataset.get("source"),
            "dataset_description": dataset.get("description"),
            "explanation": final_state.get("sql_explanation"),
        }
        if final_state.get("nl2sql_rag_fallback"):
            nl2sql_metadata["fallback_to"] = "rag"
        selected = final_state.get("matched_datasets") or []
        if len(selected) == 2:
            nl2sql_metadata["document_title"] = " + ".join(item["document_title"] for item in selected)
            nl2sql_metadata["dataset_description"] = "\n".join(item.get("description") or "" for item in selected)
        for field_name in (
            "numeric_fidelity_verified",
            "numeric_fidelity_corrected",
            "numeric_fidelity_method",
        ):
            if field_name in final_state:
                nl2sql_metadata[field_name] = final_state[field_name]
        if final_state.get("nl2sql_status") in {"success", "empty"}:
            nl2sql_metadata["row_count"] = final_state.get("sql_row_count", 0)
            nl2sql_metadata["execution_time_ms"] = final_state.get(
                "sql_execution_time_ms", 0
            )
        metadata["nl2sql"] = {
            key: value
            for key, value in nl2sql_metadata.items()
            if value is not None
        }
    metadata.update(_prompt_metadata_from_state(final_state))
    metadata.update(_kpi_metadata_from_state(final_state))
    hits = final_state.get("hits") or []
    sources = final_state.get("sources") or []
    is_general = (final_state.get("intent") or "").lower() == "general"
    retrieval_executed = "hits" in final_state and not is_general
    metadata["retrieval_executed"] = retrieval_executed
    metadata["hit_count"] = min(len(hits), 50_000)
    metadata["source_count"] = min(len(sources), 10_000)
    metadata["retrieval_empty"] = retrieval_executed and len(hits) == 0

    reranked_hits = final_state.get("reranked_hits") or hits
    top_hit = reranked_hits[0] if reranked_hits else None
    relevance_score = _float_or_none(top_hit.get("score")) if isinstance(top_hit, dict) else None
    metadata["relevance_score"] = relevance_score
    relevance_checked = "relevance_ok" in final_state and not is_general
    metadata["relevance_ok"] = bool(final_state.get("relevance_ok")) if relevance_checked else None
    metadata["relevance_threshold"] = settings.relevance_threshold if relevance_checked else None

    if "hallucination_score" in final_state and not is_general:
        metadata["hallucination_score"] = _float_or_none(final_state.get("hallucination_score"))
        metadata["hallucination_ok"] = bool(final_state.get("hallucination_ok"))
        metadata["hallucination_threshold"] = settings.hallucination_threshold
    else:
        metadata["hallucination_score"] = None
        metadata["hallucination_ok"] = None
        metadata["hallucination_threshold"] = None

    if "fallback_safety_score" in final_state and not is_general:
        metadata["fallback_safety_score"] = _float_or_none(final_state.get("fallback_safety_score"))
        metadata["fallback_safety_ok"] = bool(final_state.get("fallback_safety_ok"))
    else:
        metadata["fallback_safety_score"] = None
        metadata["fallback_safety_ok"] = None
    return metadata


def _kpi_metadata_from_state(final_state: dict) -> dict[str, Any]:
    kpi_event_type = final_state.get("kpi_event_type")
    kpi_intent = final_state.get("kpi_intent")
    if isinstance(kpi_event_type, str):
        return {
            "kpi_event_type": validate_kpi_event_type(kpi_event_type),
            **({"kpi_intent": kpi_intent} if isinstance(kpi_intent, str) else {}),
        }
    if isinstance(kpi_intent, str):
        event_type = infer_kpi_event_type({"intent": kpi_intent})
        if event_type:
            return {"kpi_event_type": event_type, "kpi_intent": kpi_intent}
    return {}


def _is_admin_role(user_role: str | None) -> bool:
    return user_role in _ADMIN_ROLES


def _build_access_filter(user_role: str | None) -> dict:
    """Build the server-owned filter for a broad/general document search.

    Administrators see both open and close documents; everyone else sees only open ones.
    """
    scope_match = {"any": ["open", "close"]} if _is_admin_role(user_role) else {"value": "open"}
    return {
        "must": [
            {"key": "access_scope", "match": scope_match},
            {"key": "is_conversation", "match": {"value": False}},
        ],
    }


def _build_conversation_filter(user_role: str | None, session_id: str | None) -> dict:
    """Build the server-owned filter for the current conversation attachment."""
    if not session_id:
        raise ValueError("conversation_only access_scope_mode requires session_id")
    try:
        conversation_id = str(UUID(session_id))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("conversation_only access_scope_mode requires a UUID session_id") from exc

    must = [
        {"key": "is_conversation", "match": {"value": True}},
        {"key": "conversation_id", "match": {"value": conversation_id}},
    ]
    if not _is_admin_role(user_role):
        must.append({"key": "access_scope", "match": {"value": "open"}})
    return {"must": must}


def _build_tenant_filter(tenant_id: str) -> dict:
    return {"must": [{"key": "tenant_id", "match": {"value": tenant_id}}]}


def _without_server_controlled_filters(filters: dict | None) -> dict | None:
    """Discard caller conditions for fields whose values are fixed by the server."""
    reject_retired_metadata_filters(filters)
    if not filters:
        return filters
    sanitised = dict(filters)
    for clause in ("must", "must_not", "should"):
        conditions = _filter_conditions(sanitised.get(clause))
        if not conditions:
            continue
        kept = [
            condition
            for condition in conditions
            if not (isinstance(condition, dict) and condition.get("key") in _SERVER_CONTROLLED_FILTER_FIELDS)
        ]
        if kept:
            sanitised[clause] = kept
        else:
            sanitised.pop(clause, None)
    return sanitised or None


def _filter_conditions(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _merge_filters(base: dict | None, extra: dict | None) -> dict | None:
    """Merge two Qdrant filter dicts (shallow condition-list merge)."""
    if not extra:
        return base
    if not base:
        return extra
    merged = dict(base)
    for key in ("must", "must_not", "should"):
        if key in extra:
            merged[key] = _filter_conditions(merged.get(key)) + _filter_conditions(extra.get(key))
    return merged


def _metadata_condition(field: str, value: Any) -> dict:
    """Convert one internal metadata filter into a Qdrant condition dict."""
    if field not in _FILTERABLE_METADATA_FIELDS:
        raise ValueError(f"Unsupported retrieval metadata filter field: {field}")
    if isinstance(value, dict):
        if "eq" in value:
            return {"key": field, "match": {"value": value["eq"]}}
        if "value" in value:
            return {"key": field, "match": {"value": value["value"]}}
        if "in" in value:
            return {"key": field, "match": {"any": list(value["in"])}}
        if "any" in value:
            return {"key": field, "match": {"any": list(value["any"])}}
        range_payload = {key: value[key] for key in ("gte", "gt", "lte", "lt") if key in value}
        if range_payload:
            return {"key": field, "range": range_payload}
        raise ValueError(f"Unsupported retrieval metadata filter operator for {field}")
    if isinstance(value, list):
        return {"key": field, "match": {"any": value}}
    return {"key": field, "match": {"value": value}}


def _build_metadata_filter(metadata_filters: dict | None) -> dict | None:
    """Build a Qdrant ``must`` filter from internal metadata filter options."""
    if not metadata_filters:
        return None
    return {"must": [_metadata_condition(field, value) for field, value in metadata_filters.items()]}


def _normalise_retrieval_options(options: dict | None) -> dict | None:
    """Keep only supported internal retrieval option keys and validate basics."""
    if not options:
        return None
    allowed = {
        "kpi_event_type",
        "kpi_intent",
        "is_rag",
        "selected_menu",
        "selected_area_name",
        "metadata_filters",
        "access_scope_mode",
        "sort_by",
        "sort_order",
        "offset",
        "limit",
        "page",
        "page_size",
    }
    unknown = sorted(set(options) - allowed)
    if unknown:
        raise ValueError(f"Unsupported retrieval option keys: {unknown}")
    normalised = dict(options)
    _normalise_sort(normalised.get("sort_by"), normalised.get("sort_order"))
    if "sort_order" in normalised:
        order = str(normalised["sort_order"]).lower()
        if order not in {"asc", "desc"}:
            raise ValueError("retrieval sort_order must be 'asc' or 'desc'")
        normalised["sort_order"] = order
    if "access_scope_mode" in normalised and normalised["access_scope_mode"] is not None:
        mode = str(normalised["access_scope_mode"]).lower()
        if mode not in _ACCESS_SCOPE_MODES:
            raise ValueError(f"Unsupported access_scope_mode: {normalised['access_scope_mode']}")
        normalised["access_scope_mode"] = mode
    metadata_filters = normalised.get("metadata_filters")
    if metadata_filters is not None:
        if not isinstance(metadata_filters, dict):
            raise ValueError("retrieval metadata_filters must be an object")
        protected = sorted(set(metadata_filters) & _SERVER_CONTROLLED_FILTER_FIELDS)
        if protected:
            raise ValueError(f"Server-controlled retrieval metadata filter fields: {protected}")
        _build_metadata_filter(metadata_filters)
    if "kpi_event_type" in normalised and normalised["kpi_event_type"] is not None:
        normalised["kpi_event_type"] = validate_kpi_event_type(str(normalised["kpi_event_type"]))
    if "kpi_intent" in normalised and normalised["kpi_intent"] is not None:
        kpi_intent = str(normalised["kpi_intent"])
        if infer_kpi_event_type({"intent": kpi_intent}) is None:
            raise ValueError(f"Unsupported retrieval kpi_intent: {kpi_intent}")
        normalised["kpi_intent"] = kpi_intent
    if "is_rag" in normalised and not isinstance(normalised["is_rag"], bool):
        raise ValueError("retrieval is_rag must be a boolean")
    for key in ("selected_menu", "selected_area_name"):
        if key in normalised and normalised[key] is not None and not isinstance(normalised[key], str):
            raise ValueError(f"retrieval {key} must be a string")
    for key in ("offset", "limit", "page", "page_size"):
        if key in normalised and normalised[key] is not None:
            normalised[key] = int(normalised[key])
    if "offset" in normalised and normalised["offset"] < 0:
        raise ValueError("retrieval offset must be greater than or equal to 0")
    for key in ("limit", "page", "page_size"):
        if key in normalised and normalised[key] < 1:
            raise ValueError(f"retrieval {key} must be greater than or equal to 1")
    return normalised


def _infer_kpi_intent_from_question(question: str) -> str | None:
    """Infer only narrow KPI intents that the dashboard explicitly tracks."""
    normalized = question.strip().lower()
    if not normalized:
        return None

    if any(hint in normalized for hint in _SETTLEMENT_HINTS) and (
        any(hint in normalized for hint in _SETTLEMENT_CONTEXT_HINTS)
        or any(hint in normalized for hint in _RECOMMENDATION_EXPLANATION_HINTS)
    ):
        if "추천" in normalized and any(hint in normalized for hint in _RECOMMENDATION_EXPLANATION_HINTS):
            return "settlement_recommendation_explanation"
        return "settlement_info"

    if any(hint in normalized for hint in _TOURISM_HINTS):
        if any(hint in normalized for hint in _RECOMMENDATION_HINTS):
            return "tourism_recommendation"
        return "tourism_info"

    return None


def _build_initial_state(
    *,
    question: str,
    session_id: str | None,
    tenant_id: str,
    top_k: int,
    filters: dict | None,
    retrieval_options: dict | None,
    user_role: str | None,
    stream_key: str | None,
    redis_client: sync_redis.Redis | None,
    trace_context: dict | None,
    token_save: bool | None = False,
) -> dict:
    """Assemble the ``RagState`` dict fed to ``graph.invoke``.

    The providers are resolved here (rather than inside nodes) so
    tests can monkey-patch the ``get_*`` names on this module and
    see the fakes flow through the graph. ``sparse_embedder_factory``
    is injected as a *callable* so the ``retrieve`` node can decide,
    at node-run time, whether the hybrid path actually needs a
    sparse encoder (Plan 014 dense-mode cost-zero rollback).

    Access control is derived only from the verified role, stack tenant and
    current session. Caller filters cannot override those fields.
    """
    normalised_options = _normalise_retrieval_options(retrieval_options)
    use_retrieval = (normalised_options or {}).get("is_rag") is not False
    embedder = get_embedder() if use_retrieval else None
    retriever = _get_retriever() if use_retrieval else None
    llm = get_llm()
    # Plan 016: resolve the reranker up-front for the same reason as
    # the other providers — the agentic DAG's ``rerank`` node reads
    # the instance from state, and tests can swap the factory here.
    reranker = get_reranker() if use_retrieval else None
    # Safety: SGuard input guard (None when SGUARD_ENABLED=false). Resolved
    # here like the other providers so the ``input_guard`` node reads the
    # instance from state and tests can patch ``get_input_guard``.
    input_guard = get_input_guard()
    prompts = get_prompt_provider().load_bundle(
        tenant_id,
        label=settings.langfuse_prompt_label,
    )

    metadata_filter = _build_metadata_filter((normalised_options or {}).get("metadata_filters"))
    access_scope_mode = (normalised_options or {}).get("access_scope_mode", "role")
    access_filter = (
        _build_conversation_filter(user_role, session_id)
        if access_scope_mode == "conversation_only"
        else _build_access_filter(user_role)
    )
    effective_filters = _merge_filters(_without_server_controlled_filters(filters), metadata_filter)
    effective_filters = _merge_filters(effective_filters, _build_tenant_filter(tenant_id))
    effective_filters = _merge_filters(effective_filters, access_filter)

    state: dict = {
        "question": question,
        # The redacted input is preserved across rewrite loops so
        # the hallucination judge evaluates
        # the drafted answer against the user's real intent.
        "original_question": question,
        "session_id": session_id,
        "tenant_id": tenant_id,
        "top_k": top_k,
        "filters": effective_filters,
        "retrieval_options": normalised_options,
        "user_role": user_role,
        "embedder": embedder,
        "retriever": retriever,
        "llm": llm,
        "reranker": reranker,
        "input_guard": input_guard,
        "prompts": prompts,
        # ``retrieve`` only invokes this in hybrid mode — dense mode
        # never calls it, keeping the fastembed init cost at zero.
        "sparse_embedder_factory": get_sparse_embedder if use_retrieval else None,
        "stream_key": stream_key,
        # Plan 016 loop counters / flags. Initialised here so the
        # conditional-edge decision functions never see ``None``.
        "rewrite_count": 0,
        "regenerate_count": 0,
        "regenerate_hint_active": False,
        "buffered_tokens": [],
        # RAG-API port: fallback flag. ``False`` until ``rag_fallback_node``
        # fires (zero retrieval hits). The post-generate conditional edge
        # reads this to skip the hallucination check on fallback answers.
        "is_fallback": False,
        "is_blocked": False,
        # Reset turn-local NL2SQL state so an earlier checkpoint cannot leak
        # a selected dataset or status into this request.
        "dataset_candidates": [],
        "matched_dataset": None,
        "matched_datasets": [],
        "join_policy": None,
        "generated_sql": "",
        "sql_explanation": "",
        "validated_sql": "",
        "sql_row_count": 0,
        "sql_execution_time_ms": 0,
        "nl2sql_status": "",
        "nl2sql_reason": "",
        "nl2sql_rag_fallback": False,
        "numeric_fidelity_verified": False,
        "numeric_fidelity_corrected": False,
        "numeric_fidelity_method": "not_run",
        "trace_context": trace_context or {},
        "token_save": token_save,
    }
    if normalised_options and normalised_options.get("kpi_event_type"):
        state["kpi_event_type"] = normalised_options["kpi_event_type"]
    if normalised_options and normalised_options.get("kpi_intent"):
        state["kpi_intent"] = normalised_options["kpi_intent"]
    elif "kpi_event_type" not in state:
        inferred_kpi_intent = _infer_kpi_intent_from_question(question)
        if inferred_kpi_intent is not None:
            state["kpi_intent"] = inferred_kpi_intent

    if stream_key is not None and redis_client is not None:

        def _emit_phase(phase: str, payload: dict | None) -> None:
            data = {"phase": phase}
            if payload:
                data.update(payload)
            _xadd(redis_client, stream_key, "phase", data)

        def _emit_token(token: str) -> None:
            _xadd(redis_client, stream_key, "token", token)

        state["emit_phase"] = _emit_phase
        state["emit_token"] = _emit_token
    else:
        state["emit_phase"] = None
        state["emit_token"] = None

    return state


@celery.task(
    name="rag.query",
    bind=True,
    max_retries=2,
    default_retry_delay=5,
    acks_late=True,
)
def process_query(
    self,
    *,
    question: str,
    session_id: str | None = None,
    request_message_id: str | None = None,
    tenant_id: str | None = None,
    run_id: str | None = None,
    top_k: int = 5,
    filters: dict | None = None,
    retrieval_options: dict | None = None,
    user_role: str | None = None,
    trace_context: dict | None = None,
    token_save: bool | None = False,
) -> dict:
    """Synchronous RAG query — returns full answer as task result."""
    question = redact_text(question)
    filters = redact_pii(filters)
    retrieval_options = redact_pii(retrieval_options)
    if getattr(self.request, "kwargs", None):
        self.request.kwargs = redact_pii(self.request.kwargs)
    start = time.perf_counter()
    task_id = self.request.id
    resolved_tenant_id = settings.tenant_id
    if tenant_id and tenant_id != resolved_tenant_id:
        logger.warning(
            "rag_query_ignored_request_tenant",
            task_id=task_id,
            request_tenant_id=tenant_id,
            stack_tenant_id=resolved_tenant_id,
        )
    logger.info(
        "rag_query_start",
        task_id=task_id,
        question=question[:100],
        tenant_id=resolved_tenant_id,
        retrieval_mode=settings.retrieval_mode,
    )

    with telemetry.task_trace(
        name="rag_worker.query.sync",
        session_id=session_id,
        input_payload={"question": question, "task_id": task_id},
        metadata=_langfuse_run_metadata(
            session_id=session_id,
            run_id=run_id,
            trace_context=trace_context,
        ),
        trace_context=trace_context,
    ):
        try:
            graph = get_graph(resolved_tenant_id)
            initial_state = _build_initial_state(
                question=question,
                session_id=session_id,
                tenant_id=resolved_tenant_id,
                top_k=top_k,
                filters=filters,
                retrieval_options=retrieval_options,
                user_role=user_role,
                stream_key=None,
                redis_client=None,
                trace_context=trace_context,
                token_save=token_save,
            )
            # Plan 017: thread the session into LangGraph's thread_id so
            # the checkpointer merges prior-turn state. Anonymous calls
            # fall back to a task-scoped thread (see :func:`_build_config`).
            config = _build_config(session_id, task_id)
            config = _attach_langfuse_callbacks(config, trace_context)
            with telemetry.span("rag_worker.query.invoke_graph"):
                final_state = graph.invoke(initial_state, config)

            llm_instance = initial_state["llm"]
            elapsed_ms = int(round((time.perf_counter() - start) * 1000))
            _telemetry_pipeline_summary(final_state, elapsed_ms)
            _telemetry_quality_scores(final_state, trace_context)
            telemetry.event(
                "rag_worker.query.completed",
                metadata={"processing_time_ms": elapsed_ms, "task_id": task_id},
            )
            answer = final_state.get("answer", "")
            sources = final_state.get("sources", [])
            follow_up = final_state.get("follow_up_questions", [])
            metadata = _build_metadata(
                final_state,
                llm_instance,
                elapsed_ms,
                trace_context,
            )
            payload = {
                "answer": answer,
                "sources": final_state.get("sources", []),
                "follow_up_questions": final_state.get("follow_up_questions", []),
                "metadata": metadata,
            }
            rich_response = build_rich_response(
                answer,
                question=question,
                follow_up_questions=follow_up,
                sources=sources,
            )
            if rich_response is not None:
                payload["rich_response"] = rich_response
            telemetry.set_trace_output({
                "answer": answer,
                "sources": sources,
                "follow_up_questions": follow_up,
            })
            return redact_pii(payload)
        except Exception as exc:
            # Broad catch (Plan 012 D-5): OpenAI/LangChain surface a zoo of
            # exception types (rate-limit, timeout, auth, ...) that share no
            # common httpx base class, so we normalise everything here and
            # let Celery's retry policy decide whether to re-queue.
            logger.error(
                "rag_query_engine_error",
                task_id=task_id,
                tenant_id=resolved_tenant_id,
                error=str(exc),
                error_type=type(exc).__name__,
                retries=self.request.retries,
                max_retries=self.max_retries,
            )
            telemetry.event(
                "rag_worker.query.failed",
                metadata={"error_type": type(exc).__name__, "error": str(exc)},
            )
            if self.request.retries >= self.max_retries:
                _telemetry_answer_failed_score(
                    trace_context,
                    error_type=type(exc).__name__,
                )
                raise redact_exception(exc) from None
            raise self.retry(exc=redact_exception(exc), throw=False) from None


@celery.task(
    name="rag.query_stream",
    bind=True,
    max_retries=2,
    default_retry_delay=5,
    acks_late=True,
)
def process_query_stream(
    self,
    *,
    question: str,
    session_id: str | None = None,
    request_message_id: str | None = None,
    tenant_id: str | None = None,
    stream_id: str | None = None,
    run_id: str | None = None,
    top_k: int = 5,
    filters: dict | None = None,
    retrieval_options: dict | None = None,
    user_role: str | None = None,
    trace_context: dict | None = None,
    token_save: bool | None = False,
) -> dict:
    """Streaming RAG query — appends tokens to Redis Stream ``stream:{stream_id}``.

    Plan 009 D-2: the API layer pre-allocates ``stream_id`` and starts
    XREAD-ing on that key *before* dispatching this task, so the first
    XADD below is always observed (no SUBSCRIBE-after-PUBLISH race).

    When ``stream_id`` is ``None`` (legacy callers) we fall back to
    ``self.request.id`` to preserve pre-Plan-009 behaviour. New code
    SHOULD pass ``stream_id``.

    Plan 015 routes the body through the tenant's LangGraph; each
    node emits ``phase`` events via the injected ``emit_phase`` hook
    and token XADDs via ``emit_token``. The task layer still owns
    the terminal ``sources``/``follow_up``/``metadata``/``done``
    flush so the Plan 013 retry-safety state machine remains valid —
    ``emitted_done`` flips only here, never inside a node.

    Plan 019 (B-4) — worker-owned persistence:

      * On graph success: INSERT the assistant row (status=
        ``completed``) + bump ``chat_sessions.updated_at`` in a
        single transaction *before* the terminal ``done`` XADD.
        ``done`` therefore only reaches chat-api after the row is
        committed, eliminating the "transmitted but never persisted"
        race the chat-api-side ``_persist_assistant`` couldn't
        cover (problem C in Plan 019).
      * On terminal failure (retry budget exhausted): INSERT the
        assistant row with empty content + ``status='failed'`` +
        ``error_code`` / ``error_stage``, then XADD ``error+done``.
      * Intermediate retries leave the DB untouched (Plan 013).
      * Idempotency is keyed on ``run_id`` via ``ON CONFLICT DO
        NOTHING`` so a Celery re-delivery of the same task id
        produces at most one row.

    Anonymous callers (``run_id is None`` OR ``session_id is None``)
    skip the INSERT entirely — the persistence helper detects the
    missing ids and degrades to the legacy "no DB write" behaviour
    so smoke-tests / one-off scripts keep working.
    """
    question = redact_text(question)
    filters = redact_pii(filters)
    retrieval_options = redact_pii(retrieval_options)
    if getattr(self.request, "kwargs", None):
        self.request.kwargs = redact_pii(self.request.kwargs)
    task_id = self.request.id
    sid = stream_id or task_id
    stream_key = f"stream:{sid}"
    r = _get_redis()
    start = time.perf_counter()

    # Plan 013: three-state tracker for terminal-event emission.
    # ``emitted_done`` flips True in exactly one of three places:
    #   1. happy path (after the canonical done XADD),
    #   2. terminal failure branch (retry budget exhausted),
    #   3. finally backup branch (defensive — should never fire).
    # The ``finally`` block uses it (together with a ``Retry`` check on
    # the live exception) to avoid a second flush.
    emitted_done = False
    last_error: str | None = None
    resolved_tenant_id = settings.tenant_id
    if tenant_id and tenant_id != resolved_tenant_id:
        logger.warning(
            "rag_stream_ignored_request_tenant",
            task_id=task_id,
            request_tenant_id=tenant_id,
            stack_tenant_id=resolved_tenant_id,
        )

    logger.info(
        "rag_stream_start",
        task_id=task_id,
        stream_id=sid,
        question=question[:100],
        tenant_id=resolved_tenant_id,
        retrieval_mode=settings.retrieval_mode,
    )

    with telemetry.task_trace(
        name="rag_worker.query.stream",
        session_id=session_id,
        input_payload={"question": question, "task_id": task_id, "stream_id": sid},
        metadata=_langfuse_run_metadata(
            session_id=session_id,
            run_id=run_id,
            trace_context=trace_context,
        ),
        trace_context=trace_context,
    ):
        try:
            graph = get_graph(resolved_tenant_id)
            initial_state = _build_initial_state(
                question=question,
                session_id=session_id,
                tenant_id=resolved_tenant_id,
                top_k=top_k,
                filters=filters,
                retrieval_options=retrieval_options,
                user_role=user_role,
                stream_key=stream_key,
                redis_client=r,
                trace_context=trace_context,
                token_save=token_save,
            )
            # Plan 017: same thread_id mapping as the sync task; streaming
            # flows through the same checkpointer so multi-turn history is
            # visible across SSE requests in the same conversation.
            config = _build_config(session_id, task_id)
            config = _attach_langfuse_callbacks(config, trace_context)
            with telemetry.span("rag_worker.query.invoke_graph"):
                final_state = graph.invoke(initial_state, config)

            elapsed_ms = int(round((time.perf_counter() - start) * 1000))
            _telemetry_pipeline_summary(final_state, elapsed_ms)
            _telemetry_quality_scores(final_state, trace_context)

            # Plan 019 (B-4) originally persisted before terminal flush.
            #
            # Plan 022 hotfix: a persistence-only failure (DB outage,
            # missing index, transient lock timeout, ...) must NOT trigger
            # Celery retry of the *entire* graph because that replays
            # token streams and multiplies LLM cost. We therefore isolate
            # persist exceptions from graph exceptions:
            #
            #   1. compute final payload from graph state
            #   2. best-effort persist completed assistant
            #   3. always flush sources / follow_up / metadata / done
            #
            # Graph failures still go through the retry state machine in
            # the outer ``except`` block; only persistence failures are
            # swallowed here.
            sources = final_state.get("sources", [])
            follow_up = final_state.get("follow_up_questions", [])
            answer = final_state.get("answer", "")
            llm_instance = initial_state["llm"]
            metadata_payload = _build_metadata(
                final_state,
                llm_instance,
                elapsed_ms,
                trace_context,
            )
            rich_response = build_rich_response(
                answer,
                question=question,
                follow_up_questions=follow_up,
                sources=sources,
            )

            try:
                message_id = persist_completed_assistant(
                    run_id=run_id,
                    session_id=session_id,
                    request_message_id=request_message_id,
                    content=answer,
                    sources=sources,
                    follow_up_questions=follow_up,
                    metadata=metadata_payload,
                    rich_response=rich_response,
                )
                if message_id is not None:
                    metadata_payload["message_id"] = str(message_id)
                metadata_payload["persist_status"] = "ok"
            except Exception as persist_exc:
                logger.exception(
                    "stream_completed_persist_failed_no_retry",
                    task_id=task_id,
                    stream_id=sid,
                    run_id=run_id,
                    error=str(persist_exc),
                    error_type=type(persist_exc).__name__,
                )
                metadata_payload["persist_status"] = "failed"

            # Terminal flush (Plan 013 + RL-101): rich_response, sources,
            # follow_up, metadata, done. Plain text answers simply omit
            # rich_response and rely on the canonical MessageResponse.content.
            telemetry.set_trace_output({
                "answer": answer,
                "sources": sources,
                "follow_up_questions": follow_up,
            })
            if rich_response is not None:
                _xadd(r, stream_key, "rich_response", rich_response)
            _xadd(r, stream_key, "sources", sources)
            _xadd(r, stream_key, "follow_up", follow_up)
            _xadd(r, stream_key, "metadata", metadata_payload)
            _xadd(r, stream_key, "done", None)
            emitted_done = True
            telemetry.event(
                "rag_worker.stream.completed",
                metadata={"processing_time_ms": elapsed_ms, "task_id": task_id},
            )
            return {"status": "completed", "processing_time_ms": elapsed_ms}

        except Retry:
            # Something inside the pipeline already raised ``Retry``.
            raise

        except Exception as exc:
            # Plan 012 D-5 broadened the catch beyond httpx; Plan 013 then
            # split the emission policy: only the LAST attempt writes
            # ``error + done`` to the stream.
            last_error = redact_text(str(exc))
            logger.error(
                "rag_stream_error",
                task_id=task_id,
                stream_id=sid,
                tenant_id=resolved_tenant_id,
                error=last_error,
                error_type=type(exc).__name__,
                retries=self.request.retries,
                max_retries=self.max_retries,
            )
            if self.request.retries < self.max_retries:
                raise self.retry(exc=redact_exception(exc), throw=False) from None

            classified_error = classify_error(exc)
            try:
                persist_failed_assistant(
                    run_id=run_id,
                    session_id=session_id,
                    request_message_id=request_message_id,
                    error_message=last_error,
                    error_provider=classified_error["provider"],
                    error_code=classified_error["code"],
                    error_stage=classified_error["stage"],
                )
            except Exception:
                logger.exception(
                    "stream_terminal_persist_failed",
                    task_id=task_id,
                    stream_id=sid,
                    run_id=run_id,
                )
            try:
                _xadd(r, stream_key, "error", last_error)
                _xadd(r, stream_key, "done", None)
                emitted_done = True
            except Exception:
                logger.exception(
                    "stream_terminal_xadd_failed",
                    task_id=task_id,
                    stream_id=sid,
                )
            telemetry.event(
                "rag_worker.stream.failed",
                metadata={"error_type": type(exc).__name__, "error": str(exc)},
            )
            _telemetry_answer_failed_score(
                trace_context,
                error_type=type(exc).__name__,
                error_stage=classified_error["stage"],
            )
            raise redact_exception(exc) from None

        finally:
            # Defensive backup: if ``emitted_done`` is still False AND we are
            # NOT about to reschedule a retry, flush terminal events best-effort.
            exc_info = sys.exc_info()
            is_retrying = exc_info[0] is not None and issubclass(exc_info[0], Retry)
            if not emitted_done and not is_retrying:
                try:
                    persist_failed_assistant(
                        run_id=run_id,
                        session_id=session_id,
                        request_message_id=request_message_id,
                        error_message=(last_error or "rag-worker terminated abnormally"),
                        error_provider="unknown",
                        error_code="unknown",
                        error_stage="unknown",
                    )
                except Exception:
                    logger.exception(
                        "stream_finalize_persist_failed",
                        task_id=task_id,
                        stream_id=sid,
                        run_id=run_id,
                    )
                try:
                    _xadd(
                        r,
                        stream_key,
                        "error",
                        last_error or "rag-worker terminated abnormally",
                    )
                    _xadd(r, stream_key, "done", None)
                except Exception:
                    logger.exception(
                        "stream_finalize_xadd_failed",
                        task_id=task_id,
                        stream_id=sid,
                    )

            # Plan 009 D-7: defensive EXPIRE so a chat-api crash mid-stream
            # cannot leave the key around forever.
            try:
                r.expire(stream_key, settings.stream_ttl_sec)
            except Exception:
                pass
            r.close()
