"""Qdrant retriever — dense and hybrid (Plan 012 + Plan 014 + Plan 021).

Wraps :class:`qdrant_client.QdrantClient` with a projection layer
that maps Qdrant scored points into the dict schema consumed by
``_build_sources`` in ``app.graphs.base_nodes`` and ultimately
serialised into the ``sources`` SSE event by ``app.tasks.query``.

Plan 021 extends the original four-field projection to carry the
richer metadata that ``ingest-worker`` writes into each Qdrant point
(``page_numbers``, ``section_title``, ``object_key``, ``keywords``,
``is_table``, ``has_numerical_data``). Fields that are absent from
the payload (e.g. legacy seed data) default to ``None`` / empty so
existing callers continue to work without changes.

Filter payloads may be supplied as ``qdrant_client.http.models.Filter``
or plain dicts. The retriever preserves caller conditions and always
adds ``search_active=true`` as a default safety filter. Hybrid mode
propagates the effective filter onto *each* prefetch leg so dense and
sparse see the same candidate pool before fusion.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.telemetry import telemetry

# Plan 014 contract: the named-vector keys the collection is created
# with. Kept as module-level constants so seed scripts and future
# ingest workers can import-check at a single location.
DENSE_VECTOR_NAME = "dense"
SPARSE_VECTOR_NAME = "sparse"

_DEFAULT_SORT_FIELD = "score"
_DEFAULT_SORT_ORDER = "desc"
_SEARCH_ACTIVE_CONDITION: dict[str, Any] = {"key": "search_active", "match": {"value": True}}
RETIRED_DOCUMENT_METADATA_FIELDS = frozenset(
    {
        "department",
        "business_name",
        "year",
        "region",
        "document_type",
        "published_date",
        "effective_date",
        "business_domain",
        "version",
    }
)


def _is_retired_metadata_field(field: str) -> bool:
    parts = field.replace("[]", "").split(".")
    if parts[0] in RETIRED_DOCUMENT_METADATA_FIELDS:
        return True
    if parts[0] != "parser_metadata" or len(parts) < 2:
        return False
    return any(
        parts[1] == f"{prefix}{name}"
        for prefix in ("", "admin_", "ingest_")
        for name in RETIRED_DOCUMENT_METADATA_FIELDS
    )


def reject_retired_metadata_filters(value: Any, *, _prefix: str = "") -> None:
    """Reject retired conditions rather than silently widening the query."""
    if hasattr(value, "model_dump"):
        value = value.model_dump(exclude_none=True)
    if isinstance(value, dict):
        key = value.get("key")
        qualified = f"{_prefix}.{key}" if _prefix else key
        if isinstance(key, str) and _is_retired_metadata_field(qualified):
            raise ValueError(f"Unsupported retrieval metadata filter field: {qualified}")
        for name, child in value.items():
            if name == "nested" and isinstance(child, dict) and isinstance(child.get("key"), str):
                nested_key = f"{_prefix}.{child['key']}" if _prefix else child["key"]
                reject_retired_metadata_filters({"key": nested_key})
                reject_retired_metadata_filters(child.get("filter"), _prefix=nested_key)
            else:
                reject_retired_metadata_filters(child, _prefix=_prefix)
    elif isinstance(value, list):
        for child in value:
            reject_retired_metadata_filters(child, _prefix=_prefix)


_SORTABLE_FIELDS: frozenset[str] = frozenset(
    {
        # Qdrant returns score on the ScoredPoint, not in the payload.
        "score",
        "chunk_id",
        "content",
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
        "tenant_id",
        "organization_code",
        "data_source_id",
        "access_scope",
        "is_conversation",
        "conversation_id",
        "data_source_type",
        "structure_type",
        "has_numerical_data",
        "checksum",
        "parser",
        "object_key",
        "search_active",
    }
)


def _project_points(points: list[Any]) -> list[dict]:
    """Flatten Qdrant scored points into the wire-facing dict shape.

    Preserves content, provenance and access metadata; retired document
    business classification fields are not part of the response contract.
    """
    projected: list[dict] = []
    for p in points:
        pl = p.payload or {}
        page_numbers = pl.get("page_numbers") or []
        projected.append(
            {
                "chunk_id": pl.get("chunk_id") or str(getattr(p, "id", "")),
                "document_id": pl.get("document_id", ""),
                "document_title": pl.get("document_title", ""),
                "chunk_index": pl.get("chunk_index"),
                "content": pl.get("content", ""),
                "score": float(p.score),
                "source_type": pl.get("source_type"),
                "page_numbers": page_numbers,
                "page_number": page_numbers[0] if page_numbers else None,
                "section_title": pl.get("section_title"),
                "section_path": pl.get("section_path", []),
                "article_number": pl.get("article_number"),
                "tenant_id": pl.get("tenant_id"),
                "organization_code": pl.get("organization_code"),
                "data_source_id": pl.get("data_source_id"),
                "structure_type": pl.get("structure_type"),
                "checksum": pl.get("checksum"),
                "parser": pl.get("parser"),
                "object_key": pl.get("object_key"),
                "source_url": pl.get("object_key"),
                "is_table": pl.get("is_table", False),
                "has_numerical_data": pl.get("has_numerical_data", False),
                "keywords": pl.get("keywords", []),
                "access_scope": pl.get("access_scope"),
                "is_conversation": pl.get("is_conversation", False),
                "conversation_id": pl.get("conversation_id"),
                "data_source_type": pl.get("data_source_type"),
                "search_active": pl.get("search_active"),
            }
        )
    return projected


def _normalise_sort(sort_by: str | None, sort_order: str | None) -> tuple[str, str]:
    field = sort_by or _DEFAULT_SORT_FIELD
    if field not in _SORTABLE_FIELDS:
        raise ValueError(f"Unsupported retrieval sort field: {field}")
    order = (sort_order or _DEFAULT_SORT_ORDER).lower()
    if order not in {"asc", "desc"}:
        raise ValueError(f"Unsupported retrieval sort order: {sort_order}")
    return field, order


def _sort_value(value: Any) -> Any:
    if isinstance(value, list):
        return tuple(str(v) for v in value)
    return value


def _sort_hits(hits: list[dict], *, sort_by: str, sort_order: str) -> list[dict]:
    reverse = sort_order == "desc"
    present = [hit for hit in hits if hit.get(sort_by) is not None]
    missing = [hit for hit in hits if hit.get(sort_by) is None]
    return (
        sorted(
            present,
            key=lambda hit: _sort_value(hit.get(sort_by)),
            reverse=reverse,
        )
        + missing
    )


def _window_for_options(
    *,
    top_k: int,
    offset: int,
    sort_by: str,
    sort_order: str,
) -> tuple[int, int, int, int | None]:
    """Return query/local pagination parameters for the requested options."""
    if offset < 0:
        raise ValueError("retrieval offset must be greater than or equal to 0")
    if top_k < 1:
        raise ValueError("retrieval top_k must be greater than or equal to 1")

    needs_local_window = sort_by != _DEFAULT_SORT_FIELD or sort_order != _DEFAULT_SORT_ORDER
    if not needs_local_window:
        return top_k, offset, 0, None
    return top_k + offset, 0, offset, top_k


def _apply_options(
    hits: list[dict],
    *,
    sort_by: str,
    sort_order: str,
    local_offset: int,
    local_limit: int | None,
) -> list[dict]:
    sorted_hits = _sort_hits(hits, sort_by=sort_by, sort_order=sort_order)
    if local_limit is None:
        return sorted_hits
    return sorted_hits[local_offset : local_offset + local_limit]


def _filter_payload(filters: Any | None) -> dict[str, Any]:
    reject_retired_metadata_filters(filters)
    if filters is None:
        return {}
    if isinstance(filters, dict):
        return deepcopy(filters)
    if hasattr(filters, "model_dump"):
        return filters.model_dump(exclude_none=True)
    raise TypeError(f"Unsupported Qdrant filter type: {type(filters).__name__}")


def _without_search_active_conditions(must_conditions: list[Any]) -> list[Any]:
    filtered: list[Any] = []
    for condition in must_conditions:
        payload = condition.model_dump(exclude_none=True) if hasattr(condition, "model_dump") else condition
        if isinstance(payload, dict) and payload.get("key") == "search_active":
            continue
        filtered.append(condition)
    return filtered


def _with_search_active_filter(filters: Any | None) -> dict[str, Any]:
    payload = _filter_payload(filters)
    must = payload.get("must")
    if must is None:
        payload["must"] = [deepcopy(_SEARCH_ACTIVE_CONDITION)]
        return payload

    must_conditions = _without_search_active_conditions(list(must) if isinstance(must, list) else [must])
    must_conditions.append(deepcopy(_SEARCH_ACTIVE_CONDITION))
    payload["must"] = must_conditions
    return payload


class QdrantRetriever:
    def __init__(self, *, host: str, port: int, collection: str) -> None:
        self._client = QdrantClient(host=host, port=port)
        self._collection = collection

    @property
    def collection(self) -> str:
        return self._collection

    def search(
        self,
        vector: list[float],
        *,
        top_k: int = 5,
        filters: Any | None = None,
        offset: int = 0,
        sort_by: str | None = None,
        sort_order: str | None = None,
    ) -> list[dict]:
        """Dense-only search against the named ``dense`` vector.

        Each element is a dict with keys ``document_id``,
        ``document_title``, ``content``, ``score``. Missing payload
        fields default to empty strings so downstream JSON
        serialisation never fails.
        """
        resolved_sort_by, resolved_sort_order = _normalise_sort(sort_by, sort_order)
        query_limit, query_offset, local_offset, local_limit = _window_for_options(
            top_k=top_k,
            offset=offset,
            sort_by=resolved_sort_by,
            sort_order=resolved_sort_order,
        )
        effective_filters = _with_search_active_filter(filters)

        with telemetry.span(
            "rag_worker.retrieval.qdrant_dense_search",
            metadata={
                "collection": self._collection,
                "top_k": top_k,
                "offset": offset,
                "sort_by": resolved_sort_by,
                "sort_order": resolved_sort_order,
            },
        ):
            response = self._client.query_points(
                collection_name=self._collection,
                query=vector,
                using=DENSE_VECTOR_NAME,
                limit=query_limit,
                offset=query_offset,
                query_filter=effective_filters,
                with_payload=True,
            )
        return _apply_options(
            _project_points(response.points),
            sort_by=resolved_sort_by,
            sort_order=resolved_sort_order,
            local_offset=local_offset,
            local_limit=local_limit,
        )

    def hybrid_search(
        self,
        *,
        dense_vector: list[float],
        sparse_indices: list[int],
        sparse_values: list[float],
        top_k: int = 5,
        prefetch_limit: int = 20,
        rrf_k: int = 60,
        dense_weight: float = 0.4,
        sparse_weight: float = 0.6,
        filters: Any | None = None,
        offset: int = 0,
        sort_by: str | None = None,
        sort_order: str | None = None,
    ) -> list[dict]:
        """Dense + sparse retrieval fused server-side via RRF.

        ``qm.RrfQuery`` is the query type accepted by qdrant-client;
        its nested ``qm.Rrf`` applies ``rrf_k`` and the weights in the
        same order as the prefetch legs below: dense first, sparse second.
        """
        resolved_sort_by, resolved_sort_order = _normalise_sort(sort_by, sort_order)
        query_limit, query_offset, local_offset, local_limit = _window_for_options(
            top_k=top_k,
            offset=offset,
            sort_by=resolved_sort_by,
            sort_order=resolved_sort_order,
        )
        candidate_limit = max(prefetch_limit, query_limit)
        effective_filters = _with_search_active_filter(filters)

        prefetch = [
            qm.Prefetch(
                query=list(dense_vector),
                using=DENSE_VECTOR_NAME,
                limit=candidate_limit,
                filter=effective_filters,
            ),
            qm.Prefetch(
                query=qm.SparseVector(
                    indices=list(sparse_indices),
                    values=list(sparse_values),
                ),
                using=SPARSE_VECTOR_NAME,
                limit=candidate_limit,
                filter=effective_filters,
            ),
        ]

        with telemetry.span(
            "rag_worker.retrieval.qdrant_hybrid_search",
            metadata={
                "collection": self._collection,
                "top_k": top_k,
                "prefetch_limit": prefetch_limit,
                "rrf_k": rrf_k,
                "dense_weight": dense_weight,
                "sparse_weight": sparse_weight,
                "offset": offset,
                "sort_by": resolved_sort_by,
                "sort_order": resolved_sort_order,
            },
        ):
            response = self._client.query_points(
                collection_name=self._collection,
                prefetch=prefetch,
                query=qm.RrfQuery(
                    rrf=qm.Rrf(
                        k=rrf_k,
                        weights=[dense_weight, sparse_weight],
                    ),
                ),
                limit=query_limit,
                offset=query_offset,
                query_filter=effective_filters,
                with_payload=True,
            )
        return _apply_options(
            _project_points(response.points),
            sort_by=resolved_sort_by,
            sort_order=resolved_sort_order,
            local_offset=local_offset,
            local_limit=local_limit,
        )
