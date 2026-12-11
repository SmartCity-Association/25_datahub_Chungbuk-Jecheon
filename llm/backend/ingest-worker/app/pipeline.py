"""offline 파이프라인 구현 — 문서 파싱, 청크 생성, 메타데이터 태깅, RustFS 업로드 등"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from app.chunking import chunk_nodes
from app.cleaning import clean_nodes
from app.cleaning.pii import mask_nodes
from app.config import settings
from app.models import PipelineResult
from app.models.retired_metadata import clean_parser_metadata
from app.parsers import SUPPORTED_EXTENSIONS, parse_document_with_metadata, validate_document_type
from app.storage.operations import build_object_key, upload_document
from app.tagging import tag_document_metadata
from app.telemetry import telemetry

logger = logging.getLogger(__name__)

# 문서 작성자 등 파일 속성이 들어 있고 정규식으로는 이름을 잡을 수 없어, 마스킹 대신 저장에서 뺀다.
_PERSONAL_PARSER_METADATA_KEYS = frozenset({"kordoc_metadata"})


def discover_inputs(path: Path) -> list[Path]:
    """경로에서 지원되는 확장자 파일을 검색 후 반환"""
    if path.is_file():
        validate_document_type(path)
        return [path]
    if not path.is_dir():
        raise FileNotFoundError(path)
    return sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS)


def run_offline_pipeline(
    file_path: Path,
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    skip_if_exists: bool = False,
    original_filename: str | None = None,
    upload_to_storage: bool = True,
    existing_object_key: str | None = None,
    storage_tenant_id: str | None = None,
    storage_organization_code: str | None = None,
    storage_conversation_id: str | None = None,
) -> PipelineResult | None:
    """
    단일 문서 파일을 색인 가능한 PipelineResult로 변환합니다.
    - 입력: 로컬 또는 공유 volume에 존재하는 문서 파일 1개
    - 단계: 파싱 -> 노드 정제 -> 메타데이터 태깅 -> RustFS 원본 업로드 시도 -> 청크 생성
    - 반환: metadata, parsed nodes, chunks를 담은 PipelineResult
    - skip_if_exists=True이면 권한 namespace까지 반영한 document_id를 PostgreSQL에서 확인하고,
      이미 있으면 None을 반환합니다.
    - upload_to_storage=False이면 RustFS 업로드 없이 preview/dry-run 용 결과만 생성합니다.
    - existing_object_key가 있으면 이미 저장된 원본으로 보고 재업로드하지 않고 metadata에 기록합니다.
    - storage tenant/organization/conversation은 document ID의 권한 namespace와 원본 저장 영역을 결정합니다.
    - embedding, Qdrant upsert, PostgreSQL metadata 저장은 이 함수 밖의 caller가 수행합니다.
    """
    validate_document_type(file_path)
    if original_filename is not None:
        validate_document_type(original_filename)
    file_path = file_path.resolve()
    started_at = time.perf_counter()
    timings_ms: dict[str, int] = {}

    with telemetry.span(
        "ingest_worker.pipeline.parse_document",
        metadata={"filename": file_path.name},
    ):
        stage_started_at = time.perf_counter()
        nodes, parser, parser_metadata = parse_document_with_metadata(file_path)
        timings_ms["parse_ms"] = _elapsed_ms(stage_started_at)

    with telemetry.span("ingest_worker.pipeline.clean_nodes", metadata={"node_count": len(nodes)}):
        stage_started_at = time.perf_counter()
        nodes = clean_nodes(nodes)
        timings_ms["clean_ms"] = _elapsed_ms(stage_started_at)

    with telemetry.span("ingest_worker.pipeline.mask_pii", metadata={"node_count": len(nodes)}):
        stage_started_at = time.perf_counter()
        nodes, pii_counts = mask_nodes(nodes)
        timings_ms["mask_ms"] = _elapsed_ms(stage_started_at)
        if pii_counts:
            # 카테고리별 건수만 남긴다. 원문 값은 로그에 쓰지 않는다.
            logger.info("pii_masked file=%s counts=%s", file_path.name, dict(pii_counts))

    with telemetry.span("ingest_worker.pipeline.tag_metadata", metadata={"parser": parser}):
        stage_started_at = time.perf_counter()
        metadata = tag_document_metadata(
            file_path=file_path,
            nodes=nodes,
            parser=parser,
            original_filename=original_filename,
            tenant_id=storage_tenant_id or settings.tenant_id,
            organization_code=storage_organization_code or settings.organization_code,
            conversation_id=storage_conversation_id,
        )
        metadata.parser_metadata = {
            key: value
            for key, value in clean_parser_metadata(parser_metadata).items()
            if key not in _PERSONAL_PARSER_METADATA_KEYS
        }
        timings_ms["tag_ms"] = _elapsed_ms(stage_started_at)

    if skip_if_exists:
        try:
            from app.indexing.metadata_db import document_exists_by_id

            if document_exists_by_id(metadata.document_id):
                logger.info("skip_duplicate document_id=%s file=%s", metadata.document_id, file_path.name)
                return None
        except Exception:
            logger.debug("metadata_db not available, skipping dedup check", exc_info=True)

    stage_started_at = time.perf_counter()
    if existing_object_key:
        metadata.object_key = existing_object_key
        logger.info("rustfs_existing_object object_key=%s file=%s", existing_object_key, file_path.name)
    elif upload_to_storage:
        # RustFS upload failure now fails the whole pipeline rather than
        # continuing with object_key=None — a document with no retrievable
        # original is treated as a failed ingest, not a degraded success.
        with telemetry.span(
            "ingest_worker.pipeline.upload_document",
            metadata={"document_id": metadata.document_id},
        ):
            object_key = build_object_key(
                document_id=metadata.document_id,
                filename=original_filename or file_path.name,
                conversation_id=storage_conversation_id,
            )
            upload_document(file_path, object_key=object_key)
            metadata.object_key = object_key
            logger.info("rustfs_upload object_key=%s file=%s", object_key, file_path.name)
    timings_ms["rustfs_upload_ms"] = _elapsed_ms(stage_started_at)

    with telemetry.span("ingest_worker.pipeline.chunk_nodes", metadata={"node_count": len(nodes)}):
        stage_started_at = time.perf_counter()
        chunks = chunk_nodes(
            metadata=metadata,
            nodes=nodes,
            chunk_size=chunk_size or settings.chunk_size,
            chunk_overlap=chunk_overlap or settings.chunk_overlap,
        )
    timings_ms["chunk_ms"] = _elapsed_ms(stage_started_at)
    timings_ms["pipeline_total_ms"] = _elapsed_ms(started_at)
    return PipelineResult(metadata=metadata, nodes=nodes, chunks=chunks, timings_ms=timings_ms)


def _elapsed_ms(started_at: float) -> int:
    return int(round((time.perf_counter() - started_at) * 1000))
