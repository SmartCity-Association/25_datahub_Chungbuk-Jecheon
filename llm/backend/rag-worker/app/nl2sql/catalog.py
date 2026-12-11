"""Role-filtered NL2SQL dataset catalog access."""

from __future__ import annotations

import re
from typing import Any

from common.logging import get_logger
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.nl2sql.database import SOURCE_DATAMART, SOURCE_NL2SQL, get_datamart_engine, get_nl2sql_engine
from app.nl2sql.errors import Nl2SqlCatalogError

logger = get_logger(__name__)

ADMIN_ROLES = frozenset({"admin", "super_admin"})
TABLE_NAME_RE = re.compile(r"^ds_(?:\d{13}|\d{17})$")
# Datamart tables keep the datamart's own names (admin-api accepts the same pattern).
DATAMART_TABLE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,62}$")
_MAX_INTENT_HINT_LENGTH = 500


def allowed_access_scopes(user_role: str | None) -> tuple[str, ...]:
    """Map the verified caller role to catalog scopes."""
    if user_role in ADMIN_ROLES:
        return ("open", "close")
    return ("open",)


def _normalise_allowed_columns(value: Any) -> list[str] | None:
    """Validate physical column names returned by information_schema."""
    if not isinstance(value, (list, tuple)) or not value:
        return None

    columns: list[str] = []
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, str):
            return None
        if not item.strip() or "\x00" in item or item in seen:
            return None
        seen.add(item)
        columns.append(item)
    return columns


def _resolve_column_list(value: Any, fallback: Any) -> str | None:
    """Prefer stored metadata and fall back to the physical table schema."""
    if value is not None and not isinstance(value, str):
        return None
    if isinstance(value, str) and value.strip():
        return value
    if not isinstance(fallback, str) or not fallback.strip():
        return None
    return fallback


def table_name_pattern(source: str | None) -> re.Pattern[str]:
    return DATAMART_TABLE_NAME_RE if source == SOURCE_DATAMART else TABLE_NAME_RE


def _normalise_table_name(value: Any, *, schema_name: str, source: str = SOURCE_NL2SQL) -> str | None:
    """Validate an optional schema prefix and return the bare table name."""
    raw_table_name = str(value or "").strip()
    parts = raw_table_name.split(".")
    if len(parts) == 1:
        table_name = parts[0]
    elif len(parts) == 2 and parts[0] == schema_name:
        table_name = parts[1]
    else:
        return None
    return table_name if table_name_pattern(source).fullmatch(table_name) else None


def _normalise_candidate(
    row: dict[str, Any],
    *,
    schema_name: str,
    source: str = SOURCE_NL2SQL,
) -> dict[str, Any] | None:
    document_id = str(row.get("document_id") or "").strip()
    document_title = str(row.get("document_title") or "").strip()
    table_name = _normalise_table_name(
        row.get("table_name"),
        schema_name=schema_name,
        source=source,
    )
    description = str(row.get("description") or "").strip() or document_title
    column_list = _resolve_column_list(row.get("column_list"), row.get("fallback_column_list"))
    allowed_columns = _normalise_allowed_columns(row.get("allowed_columns"))
    column_types = row.get("column_types")
    if not isinstance(column_types, dict):
        column_types = {}
    if (
        not document_id
        or not document_title
        or table_name is None
        or column_list is None
        or allowed_columns is None
    ):
        return None
    return {
        "document_id": document_id,
        "document_title": document_title,
        # Which database holds the table, and its schema there. Every later
        # step (SQL prompt, validation, execution) reads these per dataset.
        "source": source,
        "schema": schema_name,
        "table_name": table_name,
        "description": description,
        "column_list": column_list,
        # Admin-editable descriptions can be truncated at 2,000 characters.
        # Always expose the complete physical schema separately, including for
        # datasets ingested before this field was added.
        "physical_column_list": str(row.get("fallback_column_list") or ""),
        "allowed_columns": allowed_columns,
        "column_types": {
            name: data_type for name, data_type in column_types.items()
            if name in allowed_columns and isinstance(data_type, str) and data_type
        },
    }


def _normalise_intent_hint(
    row: dict[str, Any],
    *,
    schema_name: str,
    source: str = SOURCE_NL2SQL,
) -> str | None:
    """Return a bounded dataset title for intent routing."""
    if _normalise_table_name(row.get("table_name"), schema_name=schema_name, source=source) is None:
        return None
    document_title = str(row.get("document_title") or "").strip()
    if not document_title:
        return None
    return document_title[:_MAX_INTENT_HINT_LENGTH]


def list_dataset_intent_hints(user_role: str | None) -> list[str]:
    """Return accessible NL2SQL dataset titles for intent routing.

    This deliberately avoids information_schema and column metadata because it
    runs before every intent decision. Dataset text is treated as untrusted
    reference data by the intent prompt.
    """
    from app.config import settings

    query = text(
        """
        SELECT
            d.document_title,
            d.table_name,
            d.data_source_type
        FROM ingest.documents AS d
        WHERE d.data_source_type = ANY(CAST(:source_types AS varchar[]))
          AND d.status = 'indexed'
          AND d.access_scope = ANY(CAST(:access_scopes AS varchar[]))
        ORDER BY d.indexed_at DESC NULLS LAST, d.updated_at DESC NULLS LAST
        LIMIT :candidate_limit
        """
    )
    params = {
        "source_types": list(_enabled_sources()),
        "access_scopes": list(allowed_access_scopes(user_role)),
        "candidate_limit": settings.nl2sql_candidate_limit,
    }
    try:
        engine = get_nl2sql_engine()
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                result = connection.execute(query, params)
                rows = [dict(row) for row in result.mappings().all()]
            finally:
                transaction.rollback()
    except Exception as exc:
        if isinstance(exc, Nl2SqlCatalogError):
            raise
        if isinstance(exc, SQLAlchemyError):
            logger.warning(
                "nl2sql_intent_hint_query_failed",
                error_type=type(exc).__name__,
            )
        raise Nl2SqlCatalogError("NL2SQL intent hint lookup failed") from exc

    hints: list[str] = []
    seen: set[str] = set()
    for row in rows:
        source = row.get("data_source_type") or SOURCE_NL2SQL
        hint = _normalise_intent_hint(row, schema_name=_schema_for(source), source=source)
        if hint is None or hint in seen:
            continue
        seen.add(hint)
        hints.append(hint)
    return hints


def list_dataset_candidates(user_role: str | None) -> list[dict[str, Any]]:
    """Return recent, accessible, structurally valid datasets.

    CSV and datamart documents are read together in one query and ranked by
    the same recency order before the candidate limit applies, so neither
    source crowds the other out. Only the column lookup differs per source:
    CSV columns come from our information_schema, datamart columns from the
    datamart itself.

    Invalid metadata rows are skipped rather than forwarded to an LLM. If all
    rows are invalid the caller observes the same not-found response as an
    empty catalog, avoiding disclosure of inaccessible or malformed datasets.
    """
    from app.config import settings

    query = text(
        """
        SELECT
            d.document_id,
            d.document_title,
            d.table_name,
            d.column_list,
            d.description,
            d.data_source_type,
            schema_info.allowed_columns,
            schema_info.column_types,
            schema_info.fallback_column_list
        FROM ingest.documents AS d
        LEFT JOIN LATERAL (
            SELECT
                ARRAY_AGG(c.column_name::text ORDER BY c.ordinal_position) AS allowed_columns,
                JSONB_OBJECT_AGG(c.column_name::text, c.data_type::text) AS column_types,
                STRING_AGG(
                    c.column_name::text || '(' || UPPER(c.data_type::text) || ')',
                    '; ' ORDER BY c.ordinal_position
                ) AS fallback_column_list
            FROM information_schema.columns AS c
            WHERE d.data_source_type = 'nl2sql'
              AND c.table_schema = :schema_name
              AND c.table_name = CASE
                  WHEN POSITION('.' IN d.table_name) > 0
                      THEN SPLIT_PART(d.table_name, '.', 2)
                  ELSE d.table_name
              END
        ) AS schema_info ON TRUE
        WHERE d.data_source_type = ANY(CAST(:source_types AS varchar[]))
          AND d.status = 'indexed'
          AND d.access_scope = ANY(CAST(:access_scopes AS varchar[]))
        ORDER BY d.indexed_at DESC NULLS LAST, d.updated_at DESC NULLS LAST
        LIMIT :candidate_limit
        """
    )
    params = {
        "source_types": list(_enabled_sources()),
        "access_scopes": list(allowed_access_scopes(user_role)),
        "candidate_limit": settings.nl2sql_candidate_limit,
        "schema_name": settings.nl2sql_schema,
    }
    try:
        engine = get_nl2sql_engine()
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                result = connection.execute(query, params)
                rows = [dict(row) for row in result.mappings().all()]
            finally:
                transaction.rollback()
    except Exception as exc:
        if isinstance(exc, Nl2SqlCatalogError):
            raise
        if isinstance(exc, SQLAlchemyError):
            logger.warning(
                "nl2sql_catalog_query_failed",
                error_type=type(exc).__name__,
            )
        raise Nl2SqlCatalogError("NL2SQL catalog lookup failed") from exc

    datamart_columns = _datamart_columns(
        [str(row.get("table_name") or "") for row in rows if row.get("data_source_type") == SOURCE_DATAMART]
    )

    candidates: list[dict[str, Any]] = []
    invalid_count = 0
    for row in rows:
        source = row.get("data_source_type") or SOURCE_NL2SQL
        if source == SOURCE_DATAMART:
            schema_info = datamart_columns.get(str(row.get("table_name") or ""))
            if schema_info is None:
                # Dropped, renamed, unreadable or datamart down: skip, never guess.
                continue
            row = {**row, **{k: v for k, v in schema_info.items() if k != "table_name"}}
        candidate = _normalise_candidate(row, schema_name=_schema_for(source), source=source)
        if candidate is None:
            invalid_count += 1
            continue
        candidates.append(candidate)

    for index, candidate in enumerate(candidates, start=1):
        candidate["dataset_id"] = index

    if invalid_count:
        logger.warning(
            "nl2sql_catalog_invalid_metadata",
            invalid_count=invalid_count,
            valid_count=len(candidates),
        )
    if rows and not candidates:
        # Registered data with unreadable/invalid schemas is a catalog failure,
        # not an empty catalog that should trigger document fallback.
        raise Nl2SqlCatalogError("NL2SQL catalog has no readable dataset schemas")
    return candidates


def _enabled_sources() -> tuple[str, ...]:
    from app.config import settings

    return (SOURCE_NL2SQL, SOURCE_DATAMART) if settings.datamart_configured else (SOURCE_NL2SQL,)


def _schema_for(source: str) -> str:
    from app.config import settings

    return settings.datamart_schema if source == SOURCE_DATAMART else settings.nl2sql_schema


# Columns of the registered datamart tables, read from the datamart itself.
# pg_catalog (not information_schema) so materialized views are included, and
# only relations this account can actually SELECT are returned.
_DATAMART_COLUMNS_SQL = """
    SELECT
        c.relname AS table_name,
        ARRAY_AGG(a.attname::text ORDER BY a.attnum) AS allowed_columns,
        JSONB_OBJECT_AGG(a.attname::text, pg_catalog.format_type(a.atttypid, NULL)) AS column_types,
        STRING_AGG(
            a.attname::text || '(' || UPPER(pg_catalog.format_type(a.atttypid, NULL)) || ')',
            '; ' ORDER BY a.attnum
        ) AS fallback_column_list
    FROM pg_catalog.pg_class AS c
    JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
    JOIN pg_catalog.pg_attribute AS a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
    WHERE n.nspname = :schema_name
      AND c.relname = ANY(CAST(:table_names AS text[]))
      AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
      AND pg_catalog.has_table_privilege(c.oid, 'SELECT')
    GROUP BY c.relname
"""


def _datamart_columns(table_names: list[str]) -> dict[str, dict[str, Any]]:
    """Live columns of the given datamart tables, keyed by table name.

    A datamart outage must not take ordinary NL2SQL datasets down with it, so
    any failure here is logged and yields no datamart columns (the datamart
    documents are then skipped).
    """
    from app.config import settings

    names = sorted({name for name in table_names if DATAMART_TABLE_NAME_RE.fullmatch(name)})
    if not names:
        return {}
    try:
        with get_datamart_engine().connect() as connection:
            transaction = connection.begin()
            try:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                connection.exec_driver_sql(f"SET LOCAL statement_timeout = {settings.nl2sql_statement_timeout_ms}")
                result = connection.execute(
                    text(_DATAMART_COLUMNS_SQL),
                    {"schema_name": settings.datamart_schema, "table_names": names},
                )
                return {row["table_name"]: dict(row) for row in result.mappings().all()}
            finally:
                transaction.rollback()
    except Exception as exc:
        logger.warning("nl2sql_datamart_catalog_unavailable", error_type=type(exc).__name__)
        return {}
