"""Verify the model's JOIN keys against authorized schemas and actual grain."""

from __future__ import annotations

from typing import Any

from sqlglot import exp, parse
from sqlglot.errors import ParseError, TokenError

from app.nl2sql.catalog import table_name_pattern
from app.nl2sql.database import SOURCE_DATAMART, SOURCE_NL2SQL, get_datamart_engine, get_nl2sql_engine
from app.nl2sql.errors import Nl2SqlValidationError
from app.nl2sql.relations import JoinPolicy


def _reject(reason: str) -> None:
    raise Nl2SqlValidationError(reason)


def _identifier(identifier: exp.Identifier) -> str:
    return identifier.name if identifier.args.get("quoted") else identifier.name.lower()


def _predicates(expression: exp.Expression) -> list[exp.Expression]:
    if isinstance(expression, exp.Paren):
        return _predicates(expression.this)
    if isinstance(expression, exp.And):
        return _predicates(expression.this) + _predicates(expression.expression)
    return [expression]


def _type_family(value: str) -> str:
    value = value.lower()
    if value in {"smallint", "integer", "bigint", "int2", "int4", "int8"}:
        return "integer"
    if value in {"text", "character varying", "character", "varchar", "char"}:
        return "text"
    return value


def _quote(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def profile_join_keys(
    schema_name: str, table_keys: dict[str, tuple[str, ...]], *, source: str = SOURCE_NL2SQL,
) -> dict[str, dict[str, int]]:
    """Inspect only trusted identifiers in a bounded read-only transaction.

    Profile each selected table once. Never execute the generated SQL during
    inference, and never inspect tables outside the caller's accessible catalog.
    """
    from app.config import settings

    try:
        engine = get_datamart_engine() if source == SOURCE_DATAMART else get_nl2sql_engine()
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                connection.exec_driver_sql(f"SET LOCAL statement_timeout = {settings.nl2sql_statement_timeout_ms}")
                profiles = {}
                for table, keys in table_keys.items():
                    columns = ", ".join(_quote(key) for key in keys)
                    distinct = f"({columns})" if len(keys) > 1 else columns
                    nulls = " OR ".join(f"{_quote(key)} IS NULL" for key in keys)
                    query = (
                        f"SELECT COUNT(*) AS row_count, COUNT(DISTINCT {distinct}) AS key_count, "
                        f"COUNT(*) FILTER (WHERE {nulls}) AS null_key_count "
                        f"FROM {_quote(schema_name)}.{_quote(table)}"
                    )
                    profiles[table] = dict(connection.exec_driver_sql(query).mappings().one())
                return profiles
            finally:
                transaction.rollback()
    except Exception as exc:
        if isinstance(exc, Nl2SqlValidationError):
            raise
        raise Nl2SqlValidationError("could not verify JOIN key uniqueness within the read-only timeout") from exc


def infer_join_policy(
    sql: str, *, schema_name: str, datasets: list[dict[str, Any]], source: str = SOURCE_NL2SQL,
) -> JoinPolicy:
    """The LLM proposes tables/keys; the backend proves a nonmultiplying side.

    Keys may have different names. No document IDs, domain-specific key names
    or tenant names are configured here. A fresh profile prevents a formerly
    unique key from silently becoming a many-to-many JOIN after data changes.
    """
    allowed = {item["table_name"]: item for item in datasets}
    pattern = table_name_pattern(source)
    if len(datasets) != 2 or len(allowed) != 2 or any(not pattern.fullmatch(name) for name in allowed):
        _reject("JOIN requires two different accessible datasets")
    try:
        statements = parse(sql, read="postgres")
    except (ParseError, TokenError) as exc:  # broken quoting fails in the tokenizer
        raise Nl2SqlValidationError("JOIN SQL could not be parsed") from exc
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        _reject("JOIN requires one SELECT")
    statement = statements[0]
    if len(list(statement.find_all(exp.Select))) != 1:
        _reject("JOIN inference does not support CTEs or subqueries")
    joins = statement.args.get("joins") or []
    if len(joins) != 1:
        _reject("exactly one INNER JOIN is required")
    join = joins[0]
    if (
        join.args.get("kind") not in (None, "", "INNER")
        or join.args.get("side") or join.args.get("method") or join.args.get("using")
        or join.args.get("on") is None
    ):
        _reject("JOIN inference requires INNER JOIN with explicit equality keys")
    tables = list(statement.find_all(exp.Table))
    if len(tables) != 2:
        _reject("JOIN must reference exactly the selected two tables")
    aliases: dict[str, str] = {}
    for table in tables:
        alias = table.args.get("alias")
        if (
            table.db != schema_name or table.catalog or table.name not in allowed
            or alias is None or not isinstance(alias.this, exp.Identifier)
        ):
            _reject("JOIN table is not accessible or has no alias")
        name = _identifier(alias.this)
        if name in aliases:
            _reject("JOIN aliases must be distinct")
        aliases[name] = table.name
    if set(aliases.values()) != set(allowed):
        _reject("JOIN must reference each selected table exactly once")
    left, right = tables[0].name, tables[1].name
    pairs: list[tuple[str, str]] = []
    for predicate in _predicates(join.args["on"]):
        if not isinstance(predicate, exp.EQ):
            _reject("JOIN keys must be column equalities joined by AND")
        columns: dict[str, str] = {}
        types: list[str] = []
        for column in (predicate.this, predicate.expression):
            if (
                not isinstance(column, exp.Column) or not isinstance(column.this, exp.Identifier)
                or not column.table or column.db or column.catalog
            ):
                _reject("JOIN keys must be qualified physical columns")
            table = aliases.get(_identifier(column.args["table"]))
            name = _identifier(column.this)
            if table is None or name not in allowed[table].get("allowed_columns", []):
                _reject("JOIN key column is not accessible")
            data_type = allowed[table].get("column_types", {}).get(name)
            if not isinstance(data_type, str) or not data_type:
                _reject("JOIN key has no physical type metadata")
            columns[table] = name
            types.append(_type_family(data_type))
        if set(columns) != {left, right} or types[0] != types[1]:
            _reject("JOIN key types or source tables are incompatible")
        pairs.append((columns[left], columns[right]))
    if not 1 <= len(pairs) <= 6 or any(len({pair[index] for pair in pairs}) != len(pairs) for index in (0, 1)):
        _reject("JOIN requires distinct column key pairs (at most six)")
    left_keys = tuple(pair[0] for pair in pairs)
    right_keys = tuple(pair[1] for pair in pairs)
    profiles = profile_join_keys(schema_name, {left: left_keys, right: right_keys}, source=source)
    if any(profile["null_key_count"] for profile in profiles.values()):
        _reject("JOIN keys contain missing values")
    unique = {table: profile["row_count"] == profile["key_count"] for table, profile in profiles.items()}
    if not any(unique.values()):
        _reject("JOIN keys produce a many-to-many relationship; include the complete key")
    if unique[left]:
        return JoinPolicy(left, right, left_keys, right_keys, one_to_one=unique[right])
    return JoinPolicy(right, left, right_keys, left_keys)
