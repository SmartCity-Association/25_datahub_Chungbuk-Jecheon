"""End-to-end NL2SQL CSV dataset ingest: validate -> upload original -> create table -> record metadata.

Rides the same RustFS-backed original-retention path as the RAG document
pipeline (``app.pipeline.run_offline_pipeline``) so an ``ingest.documents``
row for a dataset has the same ``source_path``/``checksum``/``object_key``
fields a RAG row does, instead of leaving them null.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.nl2sql.metadata import insert_dataset_metadata
from app.nl2sql.table_builder import create_dataset_table, drop_dataset_table
from app.nl2sql.xlsx_converter import convert_xlsx_to_csv
from app.storage.operations import build_object_key, delete_object, upload_document
from app.utils import sha256_file
from app.validators.csv_validator import CsvValidationResult, validate_csv

logger = logging.getLogger(__name__)

_SUPPORTED_EXTENSIONS = {".csv", ".xlsx"}


class CsvDatasetValidationError(Exception):
    """Raised when the uploaded CSV fails structural validation (step 1)."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__(f"CSV dataset validation failed: {', '.join(errors)}")
        self.errors = errors


@dataclass(slots=True)
class NL2SQLIngestResult:
    document_id: str
    table_name: str
    row_count: int
    validation: CsvValidationResult


def _rollback_rustfs_upload(object_key: str) -> None:
    """Undo a successful RustFS upload after a downstream table/metadata failure.

    Mirrors ``app.tasks.ingest._rollback_rustfs_upload`` — logged and
    swallowed rather than raised, so a rollback failure never masks the
    original error that triggered it.
    """
    try:
        delete_object(object_key=object_key)
    except Exception:
        logger.error("nl2sql_rustfs_rollback_failed object_key=%s", object_key, exc_info=True)


def ingest_csv_dataset(
    file_path: Path,
    *,
    document_title: str,
    access_scope: str | None = None,
    description: str | None = None,
    organization_code: str | None = None,
    on_progress: Callable[[int, str], None] | None = None,
    original_filename: str | None = None,
    original_file_path: Path | None = None,
) -> NL2SQLIngestResult:
    """Run the full validate -> upload -> table -> metadata pipeline for one dataset file.

    ``file_path`` is the CSV actually validated and loaded into the physical
    table. ``original_file_path`` is the file retained in RustFS and
    checksummed for ``ingest.documents`` — for a native CSV upload these are
    the same file; for an xlsx upload, ``file_path`` is the converted temp
    CSV ``ingest_dataset_file`` builds, while ``original_file_path`` is the
    actual xlsx the admin uploaded (so the retained original and its
    checksum match what they actually uploaded, not our internal conversion).

    Every step from the RustFS upload onward can fail, and all of them roll
    back to a clean pre-run state: a table-creation failure only needs the
    just-uploaded RustFS object cleaned up (table creation is one transaction
    that already rolls itself back); a metadata-insert failure needs both the
    table (already-committed by then) and the RustFS object cleaned up. A
    dataset never survives as a populated table, or an ``ingest.documents``
    row, or a retained original with no other two pointing at it.

    ``on_progress``, if given, is called with (percent 0-100, message) at
    each stage boundary, plus repeatedly during the insert phase (mapped to
    20-95%) since that's the step whose duration scales with file size. The
    caller (a Celery task) owns the final "completed"/"failed" status and any
    throttling of how often these calls actually reach Redis — this only
    reports raw progress as it happens.
    """
    validation = validate_csv(file_path)
    if not validation.is_valid:
        raise CsvDatasetValidationError(validation.errors)
    if on_progress is not None:
        on_progress(10, f"검증 완료 ({validation.row_count}행)")

    retain_path = original_file_path or file_path
    document_id = str(uuid.uuid4())
    checksum = sha256_file(retain_path)
    object_key = build_object_key(document_id=document_id, filename=original_filename or retain_path.name)
    # A failed upload here fails the ingest outright — same fail-fast principle
    # as the RAG pipeline: a dataset with no retrievable original is a failed
    # ingest, not a degraded success. Nothing else has been created yet, so
    # there's nothing to roll back at this point.
    upload_document(retain_path, object_key=object_key)

    def _on_insert_batch(rows_inserted: int) -> None:
        if on_progress is None or not validation.row_count:
            return
        percent = 20 + min(75, round(75 * rows_inserted / validation.row_count))
        on_progress(percent, f"테이블 적재 중 ({rows_inserted}/{validation.row_count}행)")

    dataset = None
    try:
        dataset = create_dataset_table(
            file_path,
            validation,
            on_batch=_on_insert_batch if on_progress is not None else None,
        )
        if on_progress is not None:
            on_progress(95, "메타데이터 저장 중")
        insert_dataset_metadata(
            dataset,
            document_id=document_id,
            document_title=document_title,
            access_scope=access_scope,
            description=description,
            organization_code=organization_code,
            source_path=str(retain_path),
            checksum=checksum,
            object_key=object_key,
        )
    except Exception:
        if dataset is not None:
            drop_dataset_table(dataset.table_name)
        _rollback_rustfs_upload(object_key)
        raise

    return NL2SQLIngestResult(
        document_id=document_id,
        table_name=dataset.table_name,
        row_count=dataset.row_count,
        validation=validation,
    )


def ingest_dataset_file(
    file_path: Path,
    *,
    document_title: str,
    access_scope: str | None = None,
    description: str | None = None,
    organization_code: str | None = None,
    on_progress: Callable[[int, str], None] | None = None,
    original_filename: str | None = None,
) -> NL2SQLIngestResult:
    """Same as ``ingest_csv_dataset``, but also accepts .xlsx.

    An xlsx upload is converted to a temp CSV first so it rides the exact
    same validate -> create table -> insert metadata pipeline as a native
    CSV upload; the temp CSV is removed once ingest finishes (or fails). The
    *original* xlsx (not the converted temp CSV) is what gets retained in
    RustFS and checksummed, via ``original_file_path`` — an admin downloading
    "the original" later should get back the xlsx they actually uploaded.
    """
    ext = file_path.suffix.lower()
    if ext not in _SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported dataset file type: {ext}")

    if ext == ".csv":
        return ingest_csv_dataset(
            file_path,
            document_title=document_title,
            access_scope=access_scope,
            description=description,
            organization_code=organization_code,
            on_progress=on_progress,
            original_filename=original_filename,
        )

    csv_path = convert_xlsx_to_csv(file_path)
    try:
        return ingest_csv_dataset(
            csv_path,
            document_title=document_title,
            access_scope=access_scope,
            description=description,
            organization_code=organization_code,
            on_progress=on_progress,
            original_filename=original_filename,
            original_file_path=file_path,
        )
    finally:
        csv_path.unlink(missing_ok=True)
