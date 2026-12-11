"""AST-based policy enforcement for LLM-generated PostgreSQL SELECTs."""

from __future__ import annotations

import re
from decimal import Decimal

from sqlglot import exp, parse
from sqlglot.errors import OptimizeError, ParseError, TokenError
from sqlglot.optimizer.scope import Scope, traverse_scope

from app.nl2sql.errors import Nl2SqlValidationError
from app.nl2sql.relations import JoinPolicy

_COMMENT_RE = re.compile(r"--|/\*|\*/")
_POSTGRES_IDENTIFIER_MAX_BYTES = 63
_MAX_CTE_COUNT = 3
_ORDER_REQUIRED_QUESTION_RE = re.compile(
    r"월별|(?<![A-Z])TOP\s*(?:\d+|N)|상위\s*\d+|하위\s*\d+|"
    r"(?:순서(?:대로)?|정렬|오름차순|내림차순)|"
    r"가장\s*(?:많|적|높|낮|크|작|비싸|저렴|증가|감소)",
    re.IGNORECASE,
)
_MONTH_OVER_MONTH_QUESTION_RE = re.compile(
    r"전월\s*(?:대비|보다)?|"
    r"가장\s*(?:많이\s*)?(?:증가|상승)(?:한)?\s*(?:달|월)",
)
_BIGGEST_MONTHLY_INCREASE_QUESTION_RE = re.compile(
    r"(?:가장|최대).*?(?:증가|상승).*?(?:달|월)|"
    r"(?:증가|상승).*?(?:가장|최대).*?(?:달|월)|"
    r"(?:달|월).*?(?:증가|상승).*?(?:가장|최대)",
)
_PERCENT_QUESTION_RE = re.compile(r"비율|점유율|퍼센트|증감률")
_DIRECTIONAL_DIFFERENCE_RE = re.compile(
    r"대비|보다|방향|증가|감소|증감|상승|하락|늘(?:어난|었|어)?|줄(?:어든|었|어)?"
)
_SAFE_FUNCTION_TYPES: tuple[type[exp.Func], ...] = (
    exp.Abs,
    exp.And,
    exp.Avg,
    exp.Case,
    exp.Cast,
    exp.Ceil,
    exp.Coalesce,
    exp.Concat,
    exp.Count,
    exp.CurrentDate,
    exp.CurrentTimestamp,
    exp.Extract,
    exp.Floor,
    exp.If,
    exp.Lag,
    exp.Length,
    exp.Lower,
    exp.Max,
    exp.Min,
    exp.Nullif,
    exp.Or,
    exp.Round,
    exp.Substring,
    exp.Sum,
    exp.TimeToStr,
    exp.TimestampTrunc,
    exp.Trim,
    exp.Upper,
)


def _reject(message: str) -> None:
    raise Nl2SqlValidationError(message)


def _validate_functions(statement: exp.Select) -> None:
    for function in statement.find_all(exp.Func):
        # SQLGlot normalizes PostgreSQL spellings into semantic AST types. For
        # example DATE_TRUNC becomes TimestampTrunc, TO_CHAR becomes TimeToStr,
        # and CASE WHEN contains Case + If nodes. Validate those stable node
        # types instead of comparing their normalized sql_name() to source SQL.
        if isinstance(function, _SAFE_FUNCTION_TYPES):
            continue
        function_name = function.sql_name().upper()
        _reject(f"function is not allowed: {function_name}")


def _is_order_alias(
    column: exp.Column,
    statement: exp.Select,
    select_aliases: set[str],
) -> bool:
    """Allow only a standalone SELECT alias in this SELECT's ORDER BY."""
    if column.table or column.name not in select_aliases:
        return False
    ordered = column.parent
    return (
        isinstance(ordered, exp.Ordered)
        and ordered.this is column
        and ordered.parent is statement.args.get("order")
    )


def _normalise_group_aliases(statement: exp.Select, allowed_columns: set[str]) -> None:
    """Resolve standalone GROUP BY aliases without authorizing new columns."""
    group = statement.args.get("group")
    if group is None:
        return

    alias_positions = {
        _result_identifier(expression.args["alias"]): position
        for position, expression in enumerate(statement.expressions, start=1)
        if isinstance(expression, exp.Alias)
    }
    for expression in list(group.expressions):
        if not isinstance(expression, exp.Column) or expression.table:
            continue
        name = _result_identifier(expression.this)
        if name in allowed_columns:
            # PostgreSQL gives input columns precedence over SELECT aliases in
            # GROUP BY. Keep that meaning when the physical column is allowed.
            continue
        position = alias_positions.get(name)
        if position is not None:
            # Bind explicitly to the SELECT item, whose expression still goes
            # through column/function validation. Leaving the alias in the SQL
            # could instead read an unapproved physical column of the same name.
            expression.replace(exp.Literal.number(position))


def _validate_scope_columns(
    scope: Scope,
    allowed_columns: set[str],
    allowed_qualifiers: set[str],
) -> None:
    statement = scope.expression
    if not isinstance(statement, exp.Select):
        _reject("only SELECT queries are allowed in CTEs")
    select_aliases = {
        expression.alias
        for expression in statement.expressions
        if isinstance(expression, exp.Alias) and expression.alias
    }

    # Scope.columns intentionally hides some SELECT-alias references. Walk the
    # current SELECT directly so aliases used inside HAVING/functions cannot
    # bypass the physical/CTE column allow-list.
    columns = (
        column
        for column in statement.find_all(exp.Column)
        if column.find_ancestor(exp.Select) is statement
    )
    for column in columns:
        if column.table and column.table not in allowed_qualifiers:
            _reject(f"column qualifier is not allowed: {column.table}")
        if column.name not in allowed_columns and not _is_order_alias(
            column,
            statement,
            select_aliases,
        ):
            _reject(f"column is not allowed: {column.name}")


def _validate_no_star(statement: exp.Select) -> None:
    for expression in statement.expressions:
        target = expression.this if isinstance(expression, exp.Alias) else expression
        if isinstance(target, exp.Star) or (
            isinstance(target, exp.Column) and isinstance(target.this, exp.Star)
        ):
            _reject("SELECT * is not allowed")


def _result_identifier(identifier: exp.Identifier) -> str:
    """Return the result label PostgreSQL exposes for an identifier."""
    value = identifier.name if identifier.args.get("quoted") else identifier.name.lower()
    return _truncate_identifier_prefix(value, _POSTGRES_IDENTIFIER_MAX_BYTES)


def _truncate_identifier_prefix(value: str, max_bytes: int) -> str:
    encoded = value.encode("utf-8")
    if len(encoded) <= max_bytes:
        return value
    return encoded[:max_bytes].decode("utf-8", errors="ignore")


def _generated_projection_base(expression: exp.Expression) -> str:
    operation = expression.sql_name().lower() if isinstance(expression, exp.Func) else expression.key.lower()
    columns = list(dict.fromkeys(column.name for column in expression.find_all(exp.Column)))
    return "_".join([operation, *columns[:2]]) if columns else f"{operation}_result"


def _generated_projection_alias(
    expression: exp.Expression,
    position: int,
    used_names: set[str],
) -> str:
    base = _generated_projection_base(expression)
    attempt = 1
    while True:
        suffix = f"_{position}" if attempt == 1 else f"_{position}_{attempt}"
        prefix = _truncate_identifier_prefix(
            base,
            _POSTGRES_IDENTIFIER_MAX_BYTES - len(suffix.encode("utf-8")),
        )
        candidate = f"{prefix}{suffix}"
        if candidate not in used_names:
            return candidate
        attempt += 1


def _normalise_projection_names(statement: exp.Select) -> None:
    """Give every result column a unique label before DB execution."""
    used_names: set[str] = set()

    # Reserve caller-provided labels first so generated aliases never rename or
    # collide with a direct column or an explicit alias that appears later.
    for expression in statement.expressions:
        identifier: exp.Identifier | None = None
        if isinstance(expression, exp.Alias):
            identifier = expression.args.get("alias")
        elif isinstance(expression, exp.Column) and isinstance(expression.this, exp.Identifier):
            identifier = expression.this
        if identifier is None:
            continue
        result_name = _result_identifier(identifier)
        if result_name in used_names:
            _reject(f"duplicate result column name: {result_name}")
        used_names.add(result_name)

    normalised: list[exp.Expression] = []
    for position, expression in enumerate(statement.expressions, start=1):
        if isinstance(expression, (exp.Alias, exp.Column)):
            normalised.append(expression)
            continue
        alias = _generated_projection_alias(expression, position, used_names)
        used_names.add(alias)
        normalised.append(exp.alias_(expression, alias, quoted=True))
    statement.set("expressions", normalised)


def _projection_names(statement: exp.Select) -> set[str]:
    names: set[str] = set()
    for expression in statement.expressions:
        identifier: exp.Identifier | None = None
        if isinstance(expression, exp.Alias):
            identifier = expression.args.get("alias")
        elif isinstance(expression, exp.Column) and isinstance(expression.this, exp.Identifier):
            identifier = expression.this
        if identifier is None:
            _reject("every CTE result column must have a name")
        names.add(_result_identifier(identifier))
    return names


def _validate_query_scopes(
    statement: exp.Select,
    *,
    schema_name: str,
    table_name: str,
    allowed_columns: set[str],
) -> None:
    """Validate one physical table plus a short, linear CTE pipeline."""
    try:
        scopes = list(traverse_scope(statement))
    except OptimizeError as exc:
        raise Nl2SqlValidationError("SQL scopes could not be resolved") from exc

    output_columns_by_scope: dict[int, set[str]] = {}
    physical_reference_count = 0

    for scope in scopes:
        select = scope.expression
        if not isinstance(select, exp.Select):
            _reject("only SELECT queries are allowed in CTEs")
        if select is not statement and select.args.get("limit") is not None:
            _reject("LIMIT is allowed only in the final SELECT")

        try:
            selected_sources = scope.selected_sources
        except OptimizeError as exc:
            raise Nl2SqlValidationError("SQL sources could not be resolved") from exc
        if len(selected_sources) != 1:
            _reject("each SELECT must read from exactly one source")

        source_name, (_, source) = next(iter(selected_sources.items()))
        if isinstance(source, exp.Table):
            physical_reference_count += 1
            if (
                source.catalog
                or source.db != schema_name
                or source.name != table_name
            ):
                _reject("table reference does not match the selected dataset")
            source_columns = allowed_columns
        elif isinstance(source, Scope):
            source_columns = output_columns_by_scope.get(id(source))
            if source_columns is None:
                _reject("CTE source could not be resolved")
        else:
            _reject("only the selected table or a validated CTE may be queried")

        _validate_no_star(select)
        _normalise_group_aliases(select, source_columns)
        _validate_scope_columns(scope, source_columns, {source_name})
        _normalise_projection_names(select)
        output_columns_by_scope[id(scope)] = _projection_names(select)

    if physical_reference_count != 1:
        _reject("exactly one physical table reference is required")


def _has_percentage_multiplier(expression: exp.Expression) -> bool:
    """Require 100.0 as a factor of the numerator, not in an unrelated term."""
    if isinstance(expression, exp.Paren):
        return _has_percentage_multiplier(expression.this)
    if isinstance(expression, exp.Mul):
        return _has_percentage_multiplier(expression.this) or _has_percentage_multiplier(expression.expression)
    return (
        isinstance(expression, exp.Literal)
        and not expression.is_string
        and re.fullmatch(r"100\.0+", str(expression.this)) is not None
    )


def _join_column(column: exp.Expression) -> tuple[str, str]:
    if (
        not isinstance(column, exp.Column)
        or not isinstance(column.this, exp.Identifier)
        or not column.table
        or column.db
        or column.catalog
    ):
        _reject("JOIN columns must use a table alias and a column name")
    return _result_identifier(column.args["table"]), _result_identifier(column.this)


def _join_predicates(expression: exp.Expression) -> list[exp.Expression]:
    if isinstance(expression, exp.Paren):
        return _join_predicates(expression.this)
    if isinstance(expression, exp.And):
        return _join_predicates(expression.this) + _join_predicates(expression.expression)
    return [expression]


def _validate_join_query(
    statement: exp.Select,
    *,
    schema_name: str,
    allowed_tables: dict[str, set[str]],
    policy: JoinPolicy,
    question: str,
) -> None:
    """Accept one flat INNER JOIN on schema- and data-verified model keys."""
    expected_tables = {policy.one_table, policy.many_table}
    many_keys = policy.many_keys or policy.keys
    if (
        len(expected_tables) != 2
        or set(allowed_tables) != expected_tables
        or any(not columns for columns in allowed_tables.values())
        or not 1 <= len(policy.keys) <= 6
        or len(policy.keys) != len(many_keys)
        or len(set(policy.keys)) != len(policy.keys)
        or len(set(many_keys)) != len(many_keys)
        or not set(policy.keys).issubset(allowed_tables.get(policy.one_table, set()))
        or not set(many_keys).issubset(allowed_tables.get(policy.many_table, set()))
    ):
        _reject("invalid inferred JOIN policy")
    if statement.find(exp.CTE) is not None:
        _reject("CTEs are not allowed in the JOIN experiment")
    joins = statement.args.get("joins") or []
    if len(joins) != 1 or len(list(statement.find_all(exp.Join))) != 1:
        _reject("exactly one INNER JOIN is required")
    join = joins[0]
    if (
        join.args.get("side")
        or join.args.get("method")
        or join.args.get("kind") not in (None, "", "INNER")
        or any(value for key, value in join.args.items() if key not in {"this", "kind", "on"})
        or join.args.get("on") is None
    ):
        _reject("only INNER JOIN with explicit ON keys is allowed")

    tables = list(statement.find_all(exp.Table))
    if len(tables) != 2:
        _reject("exactly two physical tables are required")
    aliases: dict[str, str] = {}
    for table in tables:
        alias = table.args.get("alias")
        if (
            table.catalog
            or table.db != schema_name
            or table.name not in allowed_tables
            or alias is None
            or not isinstance(alias.this, exp.Identifier)
            or alias.args.get("columns")
            or len(alias.this.name.encode("utf-8")) > _POSTGRES_IDENTIFIER_MAX_BYTES
            or any(value for key, value in table.args.items() if key not in {"this", "db", "alias"})
        ):
            _reject("JOIN tables must be selected, schema-qualified, and have distinct aliases")
        name = _result_identifier(alias.this)
        if name in aliases:
            _reject("JOIN table aliases must be distinct")
        aliases[name] = table.name
    if set(aliases.values()) != expected_tables:
        _reject("JOIN must reference each selected table exactly once")

    one_alias = next(alias for alias, table in aliases.items() if table == policy.one_table)
    many_alias = next(alias for alias, table in aliases.items() if table == policy.many_table)
    expected_keys = {
        frozenset(((one_alias, one_key), (many_alias, many_key)))
        for one_key, many_key in policy.key_pairs
    }
    actual_keys: list[frozenset[tuple[str, str]]] = []
    for predicate in _join_predicates(join.args["on"]):
        if not isinstance(predicate, exp.EQ):
            _reject("JOIN ON accepts only verified key equalities joined by AND")
        actual_keys.append(frozenset((_join_column(predicate.this), _join_column(predicate.expression))))
    if len(actual_keys) != len(expected_keys) or set(actual_keys) != expected_keys:
        _reject("JOIN ON must contain every inferred key exactly once")

    _validate_no_star(statement)
    all_columns = set().union(*allowed_tables.values())
    _normalise_group_aliases(statement, all_columns)
    select_aliases = {item.alias for item in statement.expressions if isinstance(item, exp.Alias)}
    for column in statement.find_all(exp.Column):
        if _is_order_alias(column, statement, select_aliases):
            continue
        alias, name = _join_column(column)
        table_name = aliases.get(alias)
        if table_name is None or name not in allowed_tables[table_name]:
            _reject("column is not allowed for the referenced JOIN table")

    # A parent measure is repeated once per industry. Even SUM(DISTINCT ...)
    # does not safely deduplicate regions that happen to have the same amount.
    for aggregate in statement.find_all(exp.Sum, exp.Avg, exp.Count):
        parent_columns = [
            column for column in aggregate.find_all(exp.Column)
            if aliases.get(_join_column(column)[0]) == policy.one_table
        ]
        if parent_columns and not policy.one_to_one and (
            isinstance(aggregate, (exp.Sum, exp.Avg))
            or not isinstance(aggregate.this, exp.Distinct)
        ):
            _reject("parent measures must not be aggregated after a one-to-many JOIN")
    asks_region_count = re.search(
        r"고유\s*행정동|행정동(?:의)?\s*(?:수|개수)|행정동(?:은|이)?\s*몇\s*(?:곳|개)", question,
    )
    asks_industry_combinations = re.search(r"행정동\s*[·×/]\s*업종|업종\s*조합", question)
    if asks_region_count and not asks_industry_combinations:
        for count in statement.find_all(exp.Count):
            distinct = count.this
            if not isinstance(distinct, exp.Distinct) or len(distinct.expressions) != 1:
                _reject("region counts require COUNT(DISTINCT region key)")
            target = distinct.expressions[0]
            columns = target.expressions if isinstance(target, exp.Tuple) else [target]
            if (
                any(not isinstance(column, exp.Column) for column in columns)
                or not columns
                or any(
                    column.name not in (
                        policy.keys if aliases[_join_column(column)[0]] == policy.one_table else many_keys
                    )
                    for column in columns
                )
            ):
                _reject("region counts require an inferred identifier key")
    _normalise_projection_names(statement)


def _resolved_result_expressions(statement: exp.Select) -> list[exp.Expression]:
    """Follow CTE output aliases for analysis without changing executable SQL.

    A final SELECT of a CTE column may still contain a newly computed ratio.
    Resolve its expression so moving a calculation into a CTE neither bypasses
    formula checks nor forces a stored percentage to be recalculated.
    """
    outputs: dict[int, dict[str, exp.Expression]] = {}
    for scope in traverse_scope(statement):
        sources = {name: source for name, (_, source) in scope.selected_sources.items()}

        def resolve_column(
            node: exp.Expression, *, selected_sources: dict[str, exp.Table | Scope] = sources,
        ) -> exp.Expression:
            if not isinstance(node, exp.Column):
                return node
            source = selected_sources.get(node.table) if node.table else next(iter(selected_sources.values()))
            if isinstance(source, Scope):
                return outputs[id(source)][_result_identifier(node.this)].copy()
            return node

        projections: dict[str, exp.Expression] = {}
        for projection in scope.expression.expressions:
            if isinstance(projection, exp.Alias):
                name = _result_identifier(projection.args["alias"])
                expression = projection.this
            else:
                name = _result_identifier(projection.this)
                expression = projection
            projections[name] = expression.transform(resolve_column)
        outputs[id(scope)] = projections
        if scope.expression is statement:
            return list(projections.values())
    return []


def _is_numeric_literal(expression: exp.Expression | None, value: int) -> bool:
    return (
        isinstance(expression, exp.Literal)
        and not expression.is_string
        and Decimal(str(expression.this)) == value
    )


def _validate_calculated_percentages(statement: exp.Select) -> None:
    """Check each projected ratio; stored values and %p differences need no division.

    This validates SQL structure. Physical column units remain the responsibility
    of dataset metadata and the generation prompt; names alone cannot prove them.
    """
    for expression in _resolved_result_expressions(statement):
        for division in expression.find_all(exp.Div):
            rounding = division.find_ancestor(exp.Round)
            if rounding is None or not _is_numeric_literal(rounding.args.get("decimals"), 2):
                _reject("percentage queries require ROUND(..., 2) for each calculated ratio")
            denominator = division.expression.unnest()
            if not isinstance(denominator, exp.Nullif) or not _is_numeric_literal(
                denominator.expression, 0,
            ):
                _reject("percentage queries require division by NULLIF(..., 0) for each calculated ratio")
            if not _has_percentage_multiplier(division.this):
                _reject("percentage queries require a 100.0 multiplier for each calculated ratio")


def _validate_month_over_month(statement: exp.Select) -> None:
    lags = list(statement.find_all(exp.Lag))
    if statement.find(exp.CTE) is None or not lags:
        _reject("month-over-month queries require CTEs and LAG")
    scopes = {id(scope.expression): scope for scope in traverse_scope(statement)}
    for lag in lags:
        window = lag.parent
        order = window.args.get("order") if isinstance(window, exp.Window) else None
        if order is None or not order.expressions:
            _reject("LAG requires an ordered window")
        if any(bool(item.args.get("desc")) for item in order.expressions):
            _reject("month-over-month LAG requires ascending window order")
        offset = lag.args.get("offset")
        if (offset is not None and not _is_numeric_literal(offset, 1)) or lag.args.get("default") is not None:
            _reject("LAG must use the previous month with offset 1 and no default value")
        select = lag.find_ancestor(exp.Select)
        scope = scopes[id(select)]
        sources = [source for _, source in scope.selected_sources.values()]
        if (
            not isinstance(select.parent, exp.CTE)
            or len(sources) != 1
            or not isinstance(sources[0], Scope)
            or lag.this.find(exp.AggFunc) is not None
        ):
            _reject("month-over-month LAG must read monthly values from an earlier CTE")


def _validate_question_contract(statement: exp.Select, question: str) -> None:
    normalized_question = question.strip()
    if not normalized_question:
        return
    is_biggest_monthly_increase = bool(
        _BIGGEST_MONTHLY_INCREASE_QUESTION_RE.search(normalized_question)
    )

    if _ORDER_REQUIRED_QUESTION_RE.search(normalized_question) and statement.args.get("order") is None:
        _reject("ORDER BY is required for the requested result order")

    if _MONTH_OVER_MONTH_QUESTION_RE.search(normalized_question) or is_biggest_monthly_increase:
        _validate_month_over_month(statement)

    if is_biggest_monthly_increase:
        order = statement.args.get("order")
        first_order = order.expressions[0] if order is not None and order.expressions else None
        if not isinstance(first_order, exp.Ordered) or not bool(first_order.args.get("desc")):
            _reject("the biggest monthly increase requires descending ORDER BY")
        limit = statement.args.get("limit")
        if (
            limit is None
            or not isinstance(limit.expression, exp.Literal)
            or not limit.expression.is_int
            or int(limit.expression.this) != 1
        ):
            _reject("the biggest monthly increase requires LIMIT 1")

    if _PERCENT_QUESTION_RE.search(normalized_question):
        _validate_calculated_percentages(statement)

    if "차이" in normalized_question and not _DIRECTIONAL_DIFFERENCE_RE.search(normalized_question):
        if statement.find(exp.Abs) is None:
            _reject("an unspecified difference requires ABS")


def _normalise_limit(statement: exp.Select, max_rows: int) -> None:
    limit = statement.args.get("limit")
    if limit is None:
        statement.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
        return

    value = limit.expression
    if not isinstance(value, exp.Literal) or not value.is_int:
        _reject("LIMIT must be an integer literal")
    requested = int(value.this)
    if requested < 1:
        _reject("LIMIT must be positive")
    if requested > max_rows:
        statement.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))


def validate_sql(
    sql: str,
    *,
    schema_name: str,
    table_name: str,
    allowed_columns: set[str],
    max_rows: int,
    question: str = "",
    allowed_tables: dict[str, set[str]] | None = None,
    join_policy: JoinPolicy | None = None,
) -> str:
    """Validate a single-table query or a schema- and data-verified two-table JOIN."""
    candidate_sql = sql.strip()
    if not candidate_sql:
        _reject("SQL is empty")
    if _COMMENT_RE.search(candidate_sql):
        _reject("SQL comments are not allowed")

    try:
        statements = parse(candidate_sql, read="postgres")
    except (ParseError, TokenError) as exc:  # broken quoting fails in the tokenizer
        raise Nl2SqlValidationError("SQL could not be parsed") from exc
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        _reject("exactly one SELECT statement is required")

    statement = statements[0]
    ctes = list(statement.find_all(exp.CTE))
    if len(ctes) > _MAX_CTE_COUNT:
        _reject(f"at most {_MAX_CTE_COUNT} CTEs are allowed")
    if any(not isinstance(cte.this, exp.Select) for cte in ctes):
        _reject("CTE bodies must be SELECT queries")
    with_clause = statement.args.get("with") or statement.args.get("with_")
    if with_clause is not None and bool(with_clause.args.get("recursive")):
        _reject("recursive CTEs are not allowed")
    if any(cte.args.get("alias") and cte.args["alias"].args.get("columns") for cte in ctes):
        _reject("CTE column alias lists are not allowed")

    # Nested SELECTs are permitted only as direct CTE bodies. Scalar and FROM
    # subqueries remain forbidden even when they do not produce Subquery nodes.
    for nested_select in statement.find_all(exp.Select):
        if nested_select is statement:
            continue
        if not isinstance(nested_select.parent, exp.CTE):
            _reject("subqueries are not allowed")

    forbidden_types = tuple(
        expression_type
        for expression_type in (
            exp.Subquery,
            exp.Union,
            exp.Intersect,
            exp.Except,
            getattr(exp, "Into", None),
            getattr(exp, "Lock", None),
        )
        if expression_type is not None
    )
    if any(statement.find(expression_type) is not None for expression_type in forbidden_types):
        _reject("joins, set operations, subqueries, INTO, and locks are not allowed")

    if not allowed_columns:
        _reject("the selected dataset has no allowed columns")
    _validate_functions(statement)
    if join_policy is not None and allowed_tables is not None:
        _validate_join_query(
            statement, schema_name=schema_name, allowed_tables=allowed_tables, policy=join_policy, question=question,
        )
    else:
        if statement.find(exp.Join) is not None or allowed_tables is not None or join_policy is not None:
            _reject("joins require a verified, accessible two-table policy")
        _validate_query_scopes(
            statement,
            schema_name=schema_name,
            table_name=table_name,
            allowed_columns=allowed_columns,
        )
    _validate_question_contract(statement, question)
    _normalise_limit(statement, max_rows)
    return statement.sql(dialect="postgres")
