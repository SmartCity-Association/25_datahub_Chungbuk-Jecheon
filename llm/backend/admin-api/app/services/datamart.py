"""Table checks against the external datamart (PostgreSQL/PostGIS), read-only.

The datamart is a separate system we only query. Registering a table is
"does it exist, can we SELECT it, and what are its columns" — nothing here
writes. The account the datamart gives us may be allowed to create, change and
drop tables, so read-only is enforced on our side: the session defaults to
read-only and the work runs in a READ ONLY transaction.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import asyncpg

from app.config import Settings
from app.config import settings as app_settings

# Typed by an admin and later spliced into a quoted identifier, so keep it to
# plain identifier characters (a PostgreSQL identifier is at most 63 bytes).
TABLE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]{0,62}$")

# Tables, views, materialized views, partitioned tables and foreign tables.
# information_schema.columns leaves materialized views out, so the catalog is read directly.
_COLUMNS_SQL = """
    SELECT a.attname,
           pg_catalog.format_type(a.atttypid, NULL),
           pg_catalog.format_type(a.atttypid, a.atttypmod),
           NOT a.attnotnull,
           COALESCE(pg_catalog.col_description(c.oid, a.attnum), '')
    FROM pg_catalog.pg_attribute a
    JOIN pg_catalog.pg_class c ON c.oid = a.attrelid
    JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = $1 AND c.relname = $2
      AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
      AND a.attnum > 0 AND NOT a.attisdropped
    ORDER BY a.attnum
"""


class DatamartError(Exception):
    """Base class. ``message`` is safe to show to an admin (no credentials)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class DatamartNotConfiguredError(DatamartError):
    pass


class DatamartInvalidTableNameError(DatamartError):
    pass


class DatamartTableNotFoundError(DatamartError):
    pass


class DatamartPermissionDeniedError(DatamartError):
    pass


class DatamartUnavailableError(DatamartError):
    pass


@dataclass(frozen=True)
class DatamartColumn:
    name: str
    data_type: str
    column_type: str
    nullable: bool
    comment: str
    # Sorted distinct values of a low-cardinality text column, else None.
    categorical_values: tuple[str, ...] | None = None


# Same rule as the CSV upload (ingest-worker csv_validator.MAX_CATEGORICAL_VALUES):
# a text column with 2..15 distinct non-blank values that actually repeat is
# described as "값은 ... 중 하나", so the SQL prompt uses the exact stored value.
MAX_CATEGORICAL_VALUES = 15
_TEXT_TYPES = frozenset({"character varying", "character", "text", "varchar", "char", "bpchar"})


@dataclass(frozen=True)
class DatamartTable:
    database: str
    table_name: str
    columns: tuple[DatamartColumn, ...]


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


class DatamartClient:
    def __init__(
        self,
        config: Settings | None = None,
        connect: Callable[..., Awaitable[Any]] | None = None,
    ) -> None:
        self._config = config or app_settings
        self._connect = connect or asyncpg.connect

    def is_configured(self) -> bool:
        cfg = self._config
        return bool(cfg.datamart_host and cfg.datamart_user and cfg.datamart_password and cfg.datamart_database)

    async def inspect_table(self, table_name: str) -> DatamartTable:
        """Return the table's columns, or raise a DatamartError saying why not."""
        if not self.is_configured():
            raise DatamartNotConfiguredError("데이터마트 접속 정보가 설정되지 않았습니다.")
        name = (table_name or "").strip()
        if not TABLE_NAME_RE.fullmatch(name):
            raise DatamartInvalidTableNameError(
                "테이블 이름은 영문, 숫자, 밑줄(_)만 사용할 수 있고 영문이나 밑줄로 시작해야 합니다(최대 63자)."
            )

        cfg = self._config
        try:
            connection = await self._connect(
                host=cfg.datamart_host,
                port=cfg.datamart_port,
                user=cfg.datamart_user,
                password=cfg.datamart_password,
                database=cfg.datamart_database,
                ssl=cfg.datamart_sslmode,
                timeout=cfg.datamart_connect_timeout_sec,
                command_timeout=cfg.datamart_read_timeout_sec,
                server_settings={
                    # The account may be allowed to write; this session never is.
                    "default_transaction_read_only": "on",
                    "application_name": "admin-api-datamart",
                },
            )
        except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError) as exc:
            # The driver's message can name the user and host; don't pass it on.
            raise DatamartUnavailableError("데이터마트에 접속할 수 없습니다.") from exc

        try:
            return await self._inspect(connection, name)
        except DatamartError:
            raise
        except asyncpg.InsufficientPrivilegeError as exc:
            raise DatamartPermissionDeniedError(
                "이 테이블을 조회할 권한이 없습니다. 뷰라면 뷰가 참조하는 테이블의 권한도 필요합니다."
            ) from exc
        except asyncpg.UndefinedTableError as exc:
            raise DatamartTableNotFoundError("테이블이 존재하지 않거나 조회할 수 없습니다.") from exc
        except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError) as exc:
            raise DatamartUnavailableError("데이터마트 조회 중 오류가 발생했습니다.") from exc
        finally:
            try:
                await connection.close()
            except Exception:  # noqa: BLE001 - closing must never hide the real result
                pass

    async def _inspect(self, connection: Any, name: str) -> DatamartTable:
        cfg = self._config
        schema = cfg.datamart_schema
        async with connection.transaction(readonly=True):
            # Schema and table name are bound parameters here, never spliced in.
            rows = await connection.fetch(_COLUMNS_SQL, schema, name)
            if not rows:
                raise DatamartTableNotFoundError("테이블이 존재하지 않거나 조회할 수 없습니다.")
            # Confirms SELECT on the table itself (the catalog lists tables the
            # account cannot read), without reading any rows.
            await connection.execute(f"SELECT * FROM {_quote(schema)}.{_quote(name)} LIMIT 0")
            text_columns = [row[0] for row in rows if str(row[1]).lower() in _TEXT_TYPES]
            values = await self._categorical_values(connection, schema, name, text_columns)

        columns = tuple(
            DatamartColumn(
                name=row[0],
                data_type=str(row[1]).lower(),
                column_type=str(row[2]),
                nullable=bool(row[3]),
                comment=row[4] or "",
                categorical_values=values.get(row[0]),
            )
            for row in rows
        )
        return DatamartTable(database=cfg.datamart_database, table_name=name, columns=columns)

    async def _categorical_values(
        self, connection: Any, schema: str, name: str, text_columns: list[str]
    ) -> dict[str, tuple[str, ...]]:
        """Distinct values of the low-cardinality text columns, best effort.

        Two scans at most: one counting distinct values of every text column,
        one collecting the values of the columns that qualify. Both run in a
        savepoint under a server-side statement timeout shorter than the
        connection's command timeout, so a large table only loses the value
        hints — the table itself still registers.
        """
        if not text_columns:
            return {}
        table = f"{_quote(schema)}.{_quote(name)}"
        cleaned = {column: f"NULLIF(btrim({_quote(column)}::text), '')" for column in text_columns}
        try:
            async with connection.transaction():
                await connection.execute(
                    f"SET LOCAL statement_timeout = {int(self._config.datamart_value_scan_timeout_ms)}"
                )
                counts = await connection.fetchrow(
                    "SELECT "
                    + ", ".join(f"count(DISTINCT {expr}), count({expr})" for expr in cleaned.values())
                    + f" FROM {table}"
                )
                qualifying = []
                for index, column in enumerate(text_columns):
                    distinct, non_blank = counts[2 * index], counts[2 * index + 1]
                    # Values must repeat: a column whose every value differs is not a category.
                    if 2 <= distinct <= MAX_CATEGORICAL_VALUES and distinct < non_blank:
                        qualifying.append(column)
                if not qualifying:
                    return {}
                arrays = await connection.fetchrow(
                    "SELECT "
                    + ", ".join(
                        f"array_agg(DISTINCT {cleaned[column]} ORDER BY {cleaned[column]})"
                        f" FILTER (WHERE {cleaned[column]} IS NOT NULL)"
                        for column in qualifying
                    )
                    + f" FROM {table}"
                )
        except (asyncpg.PostgresError, TimeoutError):
            # Timeout or any read problem: register without value hints.
            return {}
        return {column: tuple(arrays[index] or ()) for index, column in enumerate(qualifying)}


# Same size the NL2SQL pipeline keeps its auto-generated text under: it goes into the
# prompt, and the admin edit form re-sends the whole value on every save.
# 4000 fits the widest current datamart table (57 columns, ~2500 chars) with room for
# column comments, and leaves ~1000 chars under the 5000-char edit limit for an admin
# to add notes (an edit replaces the whole value, it does not append).
MAX_COLUMN_LIST_LENGTH = 4000


def format_column_list(columns: tuple[DatamartColumn, ...] | list[DatamartColumn]) -> str:
    """Describe the columns in the sentence style the NL2SQL prompt already uses.

    The datamart's own column comments are kept: they are usually the only
    human-readable meaning of an abbreviated column name. Whole trailing columns
    are dropped, never cut mid-sentence, when the text would run too long.
    """
    parts = []
    for column in columns:
        text = f'컬럼 "{column.name}"의 타입은 {column.data_type}'
        if column.comment:
            text += f', 설명은 "{column.comment}"'
        if column.categorical_values:
            values = ", ".join(column.categorical_values)
            text += f', 값은 "{values}" 중 하나'
        parts.append(text)

    kept: list[str] = []
    length = 0
    for part in parts:
        addition = len(part) + (2 if kept else 0)  # ", " separator after the first
        if length + addition > MAX_COLUMN_LIST_LENGTH:
            break
        kept.append(part)
        length += addition
    return ", ".join(kept)


datamart_client = DatamartClient()


async def inspect_table_async(table_name: str, client: DatamartClient | None = None) -> DatamartTable:
    return await (client or datamart_client).inspect_table(table_name)
