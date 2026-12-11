"""Observational numeric comparisons and DB result formatting for NL2SQL."""

from __future__ import annotations

import html
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

_NUMBER_PATTERN = r"[+-]?(?:(?:\d{1,3}(?:,\d{3})+)|\d+)(?:\.\d+)?(?:[eE][+-]?\d+)?"
_NUMBER_TOKEN_RE = re.compile(
    rf"(?<![\d.,])({_NUMBER_PATTERN})(?!(?:[\d,]|\.\d))"
)
_FULL_NUMBER_RE = re.compile(rf"^{_NUMBER_PATTERN}$")


@dataclass(frozen=True)
class NumericFidelityResult:
    """Numeric token comparison only; the answer is never changed.

    ``verified`` reports token agreement, not semantic correctness. Keep the
    answer/corrected fields for existing consumers, with corrected always false.
    """

    answer: str
    verified: bool
    corrected: bool
    method: str
    db_number_count: int
    answer_number_count: int
    unexpected_number_count: int
    missing_number_count: int


def _as_decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            return None
        return Decimal(str(value))
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if not isinstance(value, str):
        return None

    candidate = value.strip()
    if not _FULL_NUMBER_RE.fullmatch(candidate):
        return None
    try:
        number = Decimal(candidate.replace(",", ""))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _is_list_ordinal(text: str, match: re.Match[str]) -> bool:
    line_start = text.rfind("\n", 0, match.start()) + 1
    prefix = text[line_start : match.start()]
    suffix = text[match.end() :]
    return not prefix.strip() and re.match(r"^[.)]\s", suffix) is not None


def _number_tokens(text: str) -> list[Decimal]:
    numbers: list[Decimal] = []
    for match in _NUMBER_TOKEN_RE.finditer(text):
        if _is_list_ordinal(text, match):
            # Markdown/numbered-list ordinals are layout, not answer values.
            continue
        number = _as_decimal(match.group(1))
        if number is not None:
            numbers.append(number)
    return numbers


def _numbers_in_text(text: str) -> set[Decimal]:
    return set(_number_tokens(text))


def _db_numbers(
    rows: list[dict[str, Any]],
) -> tuple[Counter[Decimal], set[Decimal]]:
    """Return numeric value occurrences and allowed context numbers for comparison."""
    required: Counter[Decimal] = Counter()
    allowed: set[Decimal] = set()

    for row in rows:
        for column, value in row.items():
            allowed.update(_numbers_in_text(str(column)))
            number = _as_decimal(value)
            if number is not None:
                required[number] += 1
                allowed.add(number)
            elif isinstance(value, str):
                allowed.update(_numbers_in_text(value))

    allowed.add(Decimal(len(rows)))

    return required, allowed


def _safe_cell(value: Any) -> str:
    if value is None:
        raw = "NULL"
    elif isinstance(value, bool):
        raw = "true" if value else "false"
    elif isinstance(value, (dict, list)):
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        raw = str(value)
    return (
        html.escape(raw, quote=False)
        .replace("|", "\\|")
        .replace("\r\n", " / ")
        .replace("\n", " / ")
    )


def render_db_result(rows: list[dict[str, Any]]) -> str:
    """Render exact DB rows without asking another model to reinterpret them."""
    if not rows:
        return "조건에 맞는 데이터가 없습니다"

    if len(rows) == 1 and len(rows[0]) == 1:
        column, value = next(iter(rows[0].items()))
        return f"조회 결과는 **{_safe_cell(column)}**: {_safe_cell(value)}입니다."

    columns: list[str] = []
    for row in rows:
        for column in row:
            if column not in columns:
                columns.append(column)

    header = "| " + " | ".join(_safe_cell(column) for column in columns) + " |"
    divider = "| " + " | ".join("---" for _ in columns) + " |"
    body = [
        "| " + " | ".join(_safe_cell(row.get(column)) for column in columns) + " |"
        for row in rows
    ]
    return "DB 조회 결과는 다음과 같습니다.\n\n" + "\n".join([header, divider, *body])


def verify_numeric_fidelity(
    *,
    question: str,
    rows: list[dict[str, Any]],
    answer: str,
) -> NumericFidelityResult:
    """Compare numbers for logging without rewriting or blocking the answer."""
    required, allowed_from_db = _db_numbers(rows)
    answer_tokens = _number_tokens(answer)
    answer_numbers = set(answer_tokens)
    answer_counts = Counter(answer_tokens)
    allowed = allowed_from_db | _numbers_in_text(question)
    unexpected = answer_numbers - allowed
    missing_counts = required - answer_counts

    return NumericFidelityResult(
        answer=answer,
        verified=bool(answer.strip()) and not unexpected and not missing_counts,
        corrected=False,
        method="log_only",
        db_number_count=sum(required.values()),
        answer_number_count=len(answer_tokens),
        unexpected_number_count=sum(
            count for number, count in answer_counts.items() if number in unexpected
        ),
        missing_number_count=sum(missing_counts.values()),
    )
