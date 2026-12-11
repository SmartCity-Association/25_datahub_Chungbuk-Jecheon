"""Physical table creation and bulk data load for validated NL2SQL CSV datasets.

Runs independently of the RAG ``process_document``/``metadata_db`` pipeline —
no shared imports, no shared transaction. Step 3 (writing the
``ingest.documents`` metadata row for the new table) is a separate module
that runs after this one succeeds.

Data rows are streamed off disk and loaded via Postgres COPY one batch at a
time — neither the full row set nor the full batch text is ever held in
memory at once, so peak memory stays roughly constant regardless of file
size, and COPY's bulk-load path is far faster than issuing one INSERT per
row (even batched into an executemany-style call).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import sqlalchemy as sa

from app.config import settings
from app.validators.csv_validator import (
    ColumnInfo,
    CsvValidationResult,
    _is_decimal,
    _is_integer,
    _strip_thousands_separators,
)

NL2SQL_SCHEMA = "nl2sql"
_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d")
INSERT_BATCH_SIZE = 1000


@dataclass(slots=True)
class DatasetTableResult:
    table_name: str  # schema-qualified, e.g. "nl2sql.ds_20260907153012123"
    row_count: int
    columns: list[ColumnInfo]


def get_engine() -> sa.Engine:
    return sa.create_engine(settings.database_url, pool_pre_ping=True)


def generate_table_name() -> str:
    """A short, collision-safe physical table name: ``ds_<YYYYMMDDHHMMSSmmm>``."""
    return f"ds_{datetime.now():%Y%m%d%H%M%S%f}"[:-3]


def create_dataset_table(
    file_path: Path,
    validation: CsvValidationResult,
    *,
    table_name: str | None = None,
    on_batch: Callable[[int], None] | None = None,
) -> DatasetTableResult:
    """CREATE TABLE + bulk INSERT for a validated CSV, in a single transaction.

    A failure partway through (e.g. a bad row) rolls back the CREATE TABLE too,
    so callers never see an orphaned empty table. Requires an already-validated
    ``CsvValidationResult`` — validation (step 1) is the caller's job.

    ``on_batch``, if given, is called with the running row-insert count after
    every COPY batch (see ``_insert_rows``) — the caller's hook for progress
    reporting on the insert phase, which dominates wall-clock time on a large
    file. How often to actually act on it (e.g. throttling Redis writes) is
    the caller's concern, not this module's.
    """
    if not validation.is_valid:
        raise ValueError("create_dataset_table requires a validated (is_valid) CsvValidationResult")

    bare_name = table_name or generate_table_name()

    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(sa.text(f"CREATE SCHEMA IF NOT EXISTS {NL2SQL_SCHEMA}"))
        conn.execute(sa.text(_build_create_table_sql(bare_name, validation.columns)))
        rows = _iter_data_rows(file_path, validation)
        inserted = _insert_rows(conn, bare_name, validation.columns, rows, on_batch=on_batch)

    return DatasetTableResult(
        table_name=f"{NL2SQL_SCHEMA}.{bare_name}",
        row_count=inserted,
        columns=validation.columns,
    )


def drop_dataset_table(table_name: str) -> None:
    """Drop a table this module created.

    Used as failure-cleanup by the caller (e.g. when the metadata-row insert
    that should follow table creation fails), so a dataset never ends up as a
    populated table with no ``ingest.documents`` row pointing at it.
    """
    bare_name = table_name.split(".", 1)[1] if "." in table_name else table_name
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(sa.text(f"DROP TABLE IF EXISTS {NL2SQL_SCHEMA}.{_quote_ident(bare_name)}"))


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _build_create_table_sql(bare_name: str, columns: list[ColumnInfo]) -> str:
    column_defs = ", ".join(f"{_quote_ident(col.name)} {col.inferred_type}" for col in columns)
    return f"CREATE TABLE {NL2SQL_SCHEMA}.{_quote_ident(bare_name)} ({column_defs})"


def _iter_data_rows(file_path: Path, validation: CsvValidationResult) -> Iterator[list[str]]:
    """Stream data rows using the encoding/delimiter validate_csv already detected.

    validate_csv() only returns column metadata, not the row data itself, so
    the file is read a second time here — but one row at a time, not as one
    big list, since a second full in-memory copy would erase the point of
    validate_csv() having streamed its own pass.
    """
    with file_path.open("r", encoding=validation.encoding, newline="") as f:
        reader = csv.reader(f, delimiter=validation.delimiter)
        next(reader, None)  # header — already accounted for by validation
        yield from reader


def _normalize_cell(raw_value: str, inferred_type: str) -> object:
    """Coerce a raw cell to its column's inferred type, or None (NULL) if it doesn't fit.

    validate_csv() tolerates up to 10% of a column's values not matching the
    dominant type (MIN_TYPE_CONSISTENCY_RATIO) — a placeholder like "-" for a
    missing rating, say — and still infers that dominant type for the whole
    column. Those minority values have to become NULL here rather than being
    passed through as-is, or COPY fails outright on the first one it hits
    (Postgres can't cast "-" into a NUMERIC column) and rolls back the entire
    table, not just that one row.
    """
    value = raw_value.strip()
    if not value:
        return None
    if inferred_type == "DATE":
        for date_format in _DATE_FORMATS:
            try:
                return datetime.strptime(value, date_format).date().isoformat()
            except ValueError:
                continue
        return None
    if inferred_type in ("INTEGER", "BIGINT"):
        if _is_integer(value):
            return value
        stripped = _strip_thousands_separators(value)
        return stripped if stripped is not None and _is_integer(stripped) else None
    if inferred_type == "NUMERIC":
        if _is_integer(value) or _is_decimal(value):
            return value
        stripped = _strip_thousands_separators(value)
        return stripped if stripped is not None else None
    return value


def _insert_rows(
    conn: sa.Connection,
    bare_name: str,
    columns: list[ColumnInfo],
    rows: Iterable[list[str]],
    *,
    on_batch: Callable[[int], None] | None = None,
) -> int:
    column_sql = ", ".join(_quote_ident(col.name) for col in columns)
    copy_sql = f"COPY {NL2SQL_SCHEMA}.{_quote_ident(bare_name)} ({column_sql}) FROM STDIN WITH (FORMAT csv)"
    # conn.connection is the raw DBAPI (psycopg2) connection backing this
    # SQLAlchemy Connection — same transaction, so COPY here still rolls
    # back with everything else on failure. COPY is Postgres's bulk-load
    # path: one text stream per batch instead of one INSERT statement (or
    # bound parameter set) per row, which is what made the plain-INSERT
    # version slow at a million-row scale.
    raw_cursor = conn.connection.cursor()

    total = 0
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    batch_count = 0
    for row in rows:
        csv_row = []
        for i, col in enumerate(columns):
            raw_value = row[i] if i < len(row) else ""
            value = _normalize_cell(raw_value, col.inferred_type)
            csv_row.append("" if value is None else value)
        writer.writerow(csv_row)
        batch_count += 1
        if batch_count >= INSERT_BATCH_SIZE:
            buffer.seek(0)
            raw_cursor.copy_expert(copy_sql, buffer)
            total += batch_count
            if on_batch is not None:
                on_batch(total)
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            batch_count = 0
    if batch_count:
        buffer.seek(0)
        raw_cursor.copy_expert(copy_sql, buffer)
        total += batch_count
        if on_batch is not None:
            on_batch(total)
    return total
