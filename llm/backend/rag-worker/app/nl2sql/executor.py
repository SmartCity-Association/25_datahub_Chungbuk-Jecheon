"""Read-only execution of validated NL2SQL statements."""

from __future__ import annotations

import datetime as dt
import time
from decimal import Decimal
from typing import Any

from common.logging import get_logger
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from app.nl2sql.database import SOURCE_DATAMART, SOURCE_NL2SQL, get_datamart_engine, get_nl2sql_engine
from app.nl2sql.errors import Nl2SqlExecutionError, Nl2SqlTimeoutError

logger = get_logger(__name__)
_QUERY_CANCELED_SQLSTATE = "57014"


def _json_safe(value: Any) -> Any:
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _is_query_timeout(exc: DBAPIError) -> bool:
    original = exc.orig
    return (
        getattr(original, "pgcode", None) == _QUERY_CANCELED_SQLSTATE
        or getattr(original, "sqlstate", None) == _QUERY_CANCELED_SQLSTATE
    )


def _unique_result_keys(column_names: list[str]) -> list[str]:
    """Keep every positional result value addressable when labels repeat."""
    base_names = [name or "column" for name in column_names]
    reserved = set(base_names)
    used: set[str] = set()
    next_suffix: dict[str, int] = {}
    unique: list[str] = []

    for base in base_names:
        candidate = base
        if candidate in used:
            suffix = next_suffix.get(base, 2)
            candidate = f"{base}_{suffix}"
            while candidate in used or candidate in reserved:
                suffix += 1
                candidate = f"{base}_{suffix}"
            next_suffix[base] = suffix + 1
        used.add(candidate)
        unique.append(candidate)
    return unique


def _serialize_rows(raw_rows: list[Any], column_names: list[str]) -> list[dict[str, Any]]:
    unique_keys = _unique_result_keys(column_names)
    if unique_keys != column_names:
        logger.warning(
            "nl2sql_duplicate_result_columns",
            column_names=column_names,
            resolved_column_names=unique_keys,
        )

    rows: list[dict[str, Any]] = []
    for row in raw_rows:
        values = tuple(row)
        if len(values) != len(unique_keys):
            raise Nl2SqlExecutionError("NL2SQL result column count mismatch")
        rows.append(
            {
                key: _json_safe(value)
                for key, value in zip(unique_keys, values, strict=True)
            }
        )
    return rows


def execute_validated_sql(validated_sql: str, *, source: str = SOURCE_NL2SQL) -> dict[str, Any]:
    """Execute a prevalidated SELECT inside a read-only transaction.

    ``source`` picks the database that holds the dataset's table (our NL2SQL
    schema or the external datamart); the statement itself is unchanged.
    """
    from app.config import settings

    started_at = time.perf_counter()
    try:
        engine = get_datamart_engine() if source == SOURCE_DATAMART else get_nl2sql_engine()
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                connection.exec_driver_sql(f"SET LOCAL statement_timeout = {settings.nl2sql_statement_timeout_ms}")
                # ``validated_sql`` has already passed the SQLGlot allow-list.
                # Passing it through ``sqlalchemy.text()`` would parse colon
                # sequences inside SQL string literals (for example
                # ``':청주시'``) as bind parameters and change its meaning.
                # Also omit the empty DBAPI parameter mapping: psycopg2 would
                # otherwise interpret literal '%' characters as placeholders.
                result = connection.exec_driver_sql(
                    validated_sql, execution_options={"no_parameters": True}
                )
                column_names = [str(name) for name in result.keys()]
                raw_rows = result.fetchmany(settings.nl2sql_result_limit + 1)
                rows = _serialize_rows(
                    raw_rows[: settings.nl2sql_result_limit],
                    column_names,
                )
            finally:
                transaction.rollback()
    except DBAPIError as exc:
        if _is_query_timeout(exc):
            raise Nl2SqlTimeoutError("NL2SQL statement timed out") from exc
        raise Nl2SqlExecutionError("NL2SQL statement execution failed") from exc
    except SQLAlchemyError as exc:
        raise Nl2SqlExecutionError("NL2SQL database operation failed") from exc

    return {
        "data": rows,
        "row_count": len(rows),
        "execution_time_ms": int(round((time.perf_counter() - started_at) * 1000)),
    }
