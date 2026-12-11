"""Ground the combined vitality/opportunity answer in a complete region result."""

from __future__ import annotations

import re
from typing import Any

from sqlglot import exp, parse_one
from sqlglot.errors import ParseError

from app.nl2sql.numeric_fidelity import render_db_result
from app.nl2sql.relations import JoinPolicy


def commerce_opportunity_answer(
    *, sql: str, rows: list[dict[str, Any]], policy: JoinPolicy, question: str, max_rows: int,
) -> tuple[str, list[dict[str, Any]]] | None:
    """Summarize one region without repeating its index for every industry.

    This optional formatter is separate from numeric comparison, which never
    rewrites an answer. Non-opportunity industries are coverage evidence, rather
    than requested results. Only format direct projections from a complete,
    unfiltered industry result for one region and month.
    """
    if not re.search(r"수요\s*기회|기회\s*업종", question) or "활력" not in question:
        return None
    if not rows or len(rows) >= max_rows:
        return None
    try:
        statement = parse_one(sql, read="postgres")
    except ParseError:
        return None
    if not isinstance(statement, exp.Select) or statement.args.get("group") or statement.args.get("distinct"):
        return None
    limit = statement.args.get("limit")
    if limit is None or str(limit.expression) != str(max_rows):
        return None
    aliases = {table.alias_or_name: table.name for table in statement.find_all(exp.Table)}
    labels: dict[tuple[str, str], str] = {}
    for projection in statement.expressions:
        column = projection.this if isinstance(projection, exp.Alias) else projection
        if not isinstance(column, exp.Column):
            return None
        identifier = projection.args["alias"] if isinstance(projection, exp.Alias) else column.this
        label = identifier.name if identifier.args.get("quoted") else identifier.name.lower()
        labels[(aliases.get(column.table, ""), column.name)] = label
    parent_fields = ("mois_dong_cd", "crtr_ym", "sigun_nm", "dong_nm", "cmrcldstrct_vtlty_snths_idx")
    child_fields = ("ksic_sclsf_cd", "ksic_sclsf_nm", "potntl_dmd_idx", "sply_stor_cnt", "dmdoppty_yn")
    if any((table, name) not in labels for table, fields in (
        (policy.one_table, parent_fields), (policy.many_table, child_fields),
    ) for name in fields):
        return None

    # The renderer may claim "no opportunity" only when the WHERE clause is
    # exactly the region+month lookup. No child filter, offset or hidden slice.
    where = statement.args.get("where")
    if where is None or statement.args.get("offset"):
        return None
    predicates = list(where.this.flatten()) if isinstance(where.this, exp.And) else [where.this]
    filtered_keys: set[str] = set()
    for predicate in predicates:
        if not isinstance(predicate, exp.EQ):
            return None
        column, literal = predicate.this, predicate.expression
        if isinstance(literal, exp.Column):
            column, literal = literal, column
        if (
            not isinstance(column, exp.Column) or not isinstance(literal, exp.Literal)
            or aliases.get(column.table) != policy.one_table or column.name not in policy.keys
        ):
            return None
        filtered_keys.add(column.name)
    if filtered_keys != set(policy.keys):
        return None

    def values(row: dict[str, Any], table: str, fields: tuple[str, ...]) -> tuple[Any, ...]:
        return tuple(row.get(labels[(table, field)]) for field in fields)

    parent = values(rows[0], policy.one_table, parent_fields)
    if any(values(row, policy.one_table, parent_fields) != parent for row in rows):
        return None
    if any(row.get(labels[(policy.many_table, "dmdoppty_yn")]) not in ("Y", "N") for row in rows):
        return None
    _, month, city, dong, index = parent
    month_text = str(month)
    if len(month_text) != 6 or not month_text.isdigit():
        return None
    period = f"{month_text[:4]}년 {int(month_text[4:])}월"
    summary = {"기준월": period, "지역": f"{city} {dong}", "상권활력지수": index}
    opportunities = [
        {
            "KSIC": row[labels[(policy.many_table, "ksic_sclsf_cd")]],
            "업종": row[labels[(policy.many_table, "ksic_sclsf_nm")]],
            "잠재수요지수": row[labels[(policy.many_table, "potntl_dmd_idx")]],
            "공급점포수": row[labels[(policy.many_table, "sply_stor_cnt")]],
        }
        for row in rows if row[labels[(policy.many_table, "dmdoppty_yn")]] == "Y"
    ]
    answer = render_db_result([summary])
    answer += (
        "\n\n수요기회로 분류된 업종은 다음과 같습니다.\n\n" + render_db_result(opportunities)
        if opportunities else "\n\n수요기회로 분류된 업종은 없습니다."
    )
    return answer, [summary, *opportunities]
