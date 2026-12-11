"""Qdrant hybrid vector(dense + sparse) upsert 처리."""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from dataclasses import asdict
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm
from qdrant_client.http.exceptions import ApiException

from app.config import settings
from app.indexing.embedder import embed_texts, encode_sparse_texts
from app.models.chunks import ChunkRecord
from app.models.metadata import DocumentMetadata
from app.models.pipeline_result import PipelineResult
from app.models.retired_metadata import clean_parser_metadata
from app.telemetry import telemetry

DENSE_VECTOR_NAME = "dense"
SPARSE_VECTOR_NAME = "sparse"

logger = logging.getLogger(__name__)


def bootstrap_qdrant_collection(
    *,
    collection_name: str | None = None,
    dense_dim: int | None = None,
) -> None:
    """문서를 ingest하기 전에 hybrid collection이 존재하는지 확인합니다.

    첫 :func:`upsert_to_qdrant` 호출과 같은 schema를 사용합니다.
    named dense vector, sparse vector, payload index를 포함합니다.

    Celery worker 내부 자동 생성보다 infra script나 CLI의 명시적 1회 provisioning에 사용합니다.
    """
    name = collection_name or settings.qdrant_collection
    dim = dense_dim if dense_dim is not None else settings.embed_dim
    client = QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
    try:
        _ensure_hybrid_collection(client, name, dense_dim=dim)
        logger.info(
            "qdrant_collection_ready",
            extra={"collection": name, "dense_dim": dim},
        )
    finally:
        client.close()


def upsert_to_qdrant(
    result: PipelineResult,
    *,
    collection_name: str,
    sparse_model: str,
    batch_size: int = 100,
) -> int:
    started_at = time.perf_counter()
    texts = [chunk.content for chunk in result.chunks]
    if not texts:
        return 0

    stage_started_at = time.perf_counter()
    with telemetry.span(
        "ingest_worker.qdrant.prepare_vectors",
        metadata={"collection": collection_name, "text_count": len(texts)},
    ):
        dense_vectors = embed_texts(texts)
    dense_embedding_ms = _elapsed_ms(stage_started_at)
    result.timings_ms["dense_embedding_ms"] = dense_embedding_ms

    stage_started_at = time.perf_counter()
    with telemetry.span(
        "ingest_worker.qdrant.prepare_sparse_vectors",
        metadata={"collection": collection_name, "text_count": len(texts), "sparse_model": sparse_model},
    ):
        sparse_vectors = encode_sparse_texts(texts, model_name=sparse_model)
    sparse_embedding_ms = _elapsed_ms(stage_started_at)
    result.timings_ms["sparse_embedding_ms"] = sparse_embedding_ms
    result.timings_ms["embedding_ms"] = dense_embedding_ms + sparse_embedding_ms

    client = QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
    points_by_collection: dict[str, list[qm.PointStruct]] = defaultdict(list)
    try:
        stage_started_at = time.perf_counter()
        target_collections = sorted({chunk.target_collection or collection_name for chunk in result.chunks})
        for target_collection in target_collections:
            _ensure_hybrid_collection(client, target_collection, dense_dim=len(dense_vectors[0]))
        result.timings_ms["qdrant_collection_ms"] = _elapsed_ms(stage_started_at)

        stage_started_at = time.perf_counter()
        with telemetry.span(
            "ingest_worker.qdrant.upsert",
            metadata={
                "collection": collection_name,
                "target_collections": target_collections,
                "batch_size": batch_size,
            },
        ):
            for chunk, dense_vector, sparse_vector in zip(result.chunks, dense_vectors, sparse_vectors, strict=True):
                sparse_indices, sparse_values = sparse_vector
                target_collection = chunk.target_collection or collection_name
                points_by_collection[target_collection].append(
                    qm.PointStruct(
                        id=chunk.chunk_id,
                        vector={
                            DENSE_VECTOR_NAME: dense_vector,
                            SPARSE_VECTOR_NAME: qm.SparseVector(indices=sparse_indices, values=sparse_values),
                        },
                        payload=_build_payload(chunk, result.metadata),
                    )
                )
            result.timings_ms["qdrant_prepare_points_ms"] = _elapsed_ms(stage_started_at)

            stage_started_at = time.perf_counter()
            for target_collection, points in points_by_collection.items():
                _delete_document_points(
                    client,
                    collection_name=target_collection,
                    document_id=result.metadata.document_id,
                )
                for index in range(0, len(points), batch_size):
                    client.upsert(collection_name=target_collection, points=points[index : index + batch_size])
            result.timings_ms["qdrant_upsert_ms"] = _elapsed_ms(stage_started_at)
    finally:
        client.close()
    result.timings_ms["qdrant_total_ms"] = _elapsed_ms(started_at)
    logger.info(
        "qdrant_upsert_completed document_id=%s document_filename=%s object_key=%s chunk_count=%s upserted_points=%s "
        "dense_embedding_ms=%s sparse_embedding_ms=%s embedding_ms=%s qdrant_collection_ms=%s "
        "qdrant_prepare_points_ms=%s qdrant_upsert_ms=%s qdrant_total_ms=%s",
        result.metadata.document_id,
        result.metadata.document_title,
        result.metadata.object_key,
        len(result.chunks),
        sum(len(points) for points in points_by_collection.values()),
        result.timings_ms["dense_embedding_ms"],
        result.timings_ms["sparse_embedding_ms"],
        result.timings_ms["embedding_ms"],
        result.timings_ms["qdrant_collection_ms"],
        result.timings_ms["qdrant_prepare_points_ms"],
        result.timings_ms["qdrant_upsert_ms"],
        result.timings_ms["qdrant_total_ms"],
    )
    return sum(len(points) for points in points_by_collection.values())


def delete_document_points(
    document_id: str,
    *,
    collection_name: str | None = None,
) -> dict[str, Any]:
    """Delete all Qdrant points for one indexed document."""
    collection = collection_name or settings.qdrant_collection
    client = QdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)
    try:
        result = _delete_document_points(
            client,
            collection_name=collection,
            document_id=document_id,
        )
        operation_id = getattr(result, "operation_id", None)
        operation_status = str(getattr(result, "status", "")) or None
        return {
            "collection": collection,
            "document_id": str(document_id),
            "operation_id": operation_id,
            "operation_status": operation_status,
            "deleted": True,
        }
    finally:
        client.close()


def _delete_document_points(
    client: QdrantClient,
    *,
    collection_name: str,
    document_id: str,
):
    return client.delete(
        collection_name=collection_name,
        points_selector=qm.Filter(
            must=[
                qm.FieldCondition(
                    key="document_id",
                    match=qm.MatchValue(value=str(document_id)),
                )
            ]
        ),
        wait=True,
    )


def _assert_hybrid_schema(client: QdrantClient, collection_name: str) -> None:
    info = client.get_collection(collection_name)
    vectors = info.config.params.vectors
    sparse_vectors = info.config.params.sparse_vectors
    if not isinstance(vectors, dict) or DENSE_VECTOR_NAME not in vectors:
        raise ValueError(f"Qdrant collection {collection_name!r} does not have named dense vector schema.")
    if not sparse_vectors or SPARSE_VECTOR_NAME not in sparse_vectors:
        raise ValueError(f"Qdrant collection {collection_name!r} does not have sparse vector schema.")


def _ensure_hybrid_collection(client: QdrantClient, collection_name: str, *, dense_dim: int) -> None:
    if client.collection_exists(collection_name):
        _assert_hybrid_schema(client, collection_name)
        _create_payload_indexes(client, collection_name)
        return

    try:
        client.create_collection(
            collection_name=collection_name,
            vectors_config={
                DENSE_VECTOR_NAME: qm.VectorParams(size=dense_dim, distance=qm.Distance.COSINE),
            },
            sparse_vectors_config={
                SPARSE_VECTOR_NAME: qm.SparseVectorParams(modifier=qm.Modifier.IDF),
            },
        )
        _create_payload_indexes(client, collection_name)
    except ApiException:
        if client.collection_exists(collection_name):
            _assert_hybrid_schema(client, collection_name)
            _create_payload_indexes(client, collection_name)
            return
        raise


def _create_payload_indexes(client: QdrantClient, collection_name: str) -> None:
    keyword_fields = [
        "tenant_id",
        "document_id",
        "organization_code",
        "data_source_id",
        "access_scope",
        "conversation_id",
        "data_source_type",
    ]
    for field_name in keyword_fields:
        _create_payload_index(
            client,
            collection_name=collection_name,
            field_name=field_name,
            field_schema=qm.PayloadSchemaType.KEYWORD,
        )
    for field_name in ("row_start", "row_end"):
        _create_payload_index(
            client,
            collection_name=collection_name,
            field_name=field_name,
            field_schema=qm.PayloadSchemaType.INTEGER,
        )
    for field_name in ("is_conversation", "search_active", "has_numerical_data"):
        _create_payload_index(
            client,
            collection_name=collection_name,
            field_name=field_name,
            field_schema=qm.PayloadSchemaType.BOOL,
        )


def _create_payload_index(
    client: QdrantClient,
    *,
    collection_name: str,
    field_name: str,
    field_schema: qm.PayloadSchemaType,
) -> None:
    try:
        client.create_payload_index(
            collection_name=collection_name,
            field_name=field_name,
            field_schema=field_schema,
        )
    except ApiException as exc:
        message = str(exc).lower()
        if "already exists" in message or "already has" in message:
            return
        raise


def _build_payload(chunk: ChunkRecord, metadata: DocumentMetadata) -> dict[str, Any]:
    payload = asdict(chunk)
    payload.update(
        {
            "document_id": metadata.document_id,
            "document_title": metadata.document_title,
            "content": chunk.content,
            "tenant_id": metadata.tenant_id,
            "organization_code": metadata.organization_code,
            "data_source_id": metadata.data_source_id,
            "checksum": metadata.checksum,
            "parser": metadata.parser,
            "parser_metadata": clean_parser_metadata(metadata.parser_metadata),
            "object_key": metadata.object_key,
            "access_scope": metadata.access_scope,
            "is_conversation": metadata.is_conversation,
            "conversation_id": metadata.conversation_id,
            "data_source_type": metadata.data_source_type,
            "search_active": True,
        }
    )
    return payload


def _elapsed_ms(started_at: float) -> int:
    return int(round((time.perf_counter() - started_at) * 1000))
