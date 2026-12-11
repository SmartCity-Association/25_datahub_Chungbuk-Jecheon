"""CSV structural validation for NL2SQL dataset ingest.

Checks whether an uploaded CSV is well-formed enough to become a physical
RDB table (encoding, header, column-count consistency, cell length, minimum
size), and infers a SQL type per column along the way so step 2 (table creation) does not need a second pass over the data.

Streams the file row by row instead of holding it in memory: encoding and
delimiter detection only look at a small leading sample, and per-column type
inference keeps running counts/maxima (``_ColumnAccumulator``) rather than
collecting every value into a list. Peak memory stays roughly constant
regardless of file size — a multi-hundred-MB CSV no longer means a
multi-GB validation pass.

Any single failed check invalidates the whole file — there is no partial
accept. ``errors`` lists every check that failed, not just the first one.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from charset_normalizer import from_bytes

MIN_COLUMNS = 2
MIN_ROWS = 5
MAX_CELL_LENGTH = 200
MAX_CELL_LENGTH_VIOLATION_RATIO = 0.05
MIN_COLUMN_COUNT_CONSISTENCY_RATIO = 0.95
MIN_TYPE_CONSISTENCY_RATIO = 0.90
MAX_CATEGORICAL_VALUES = 15

_ENCODING_SAMPLE_BYTES = 1024 * 1024
_DELIMITER_SAMPLE_CHARS = 4096
_POSTGRES_INT4_MAX = 2147483647


@dataclass(slots=True)
class ColumnInfo:
    name: str
    inferred_type: str  # e.g. "INTEGER", "BIGINT", "NUMERIC", "DATE", "VARCHAR(100)"
    # Populated only when the column stayed at or under MAX_CATEGORICAL_VALUES
    # distinct non-empty values (e.g. gender: 남자/여자, age band: 10대/20대/30대) —
    # None otherwise, including when the column was never low-cardinality to begin with.
    categorical_values: tuple[str, ...] | None = None


@dataclass(slots=True)
class CsvValidationResult:
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    encoding: str | None = None
    delimiter: str | None = None
    row_count: int = 0
    columns: list[ColumnInfo] = field(default_factory=list)


def validate_csv(file_path: Path) -> CsvValidationResult:
    if file_path.stat().st_size == 0:
        return CsvValidationResult(is_valid=False, errors=["empty_file"])

    encoding = _detect_encoding(file_path)
    if encoding is None:
        return CsvValidationResult(is_valid=False, errors=["encoding_detection_failed"])

    header: list[str] | None = None
    normalized_names: list[str] = []
    accumulators: list[_ColumnAccumulator] = []
    row_count = 0
    consistent_count = 0
    total_cell_count = 0
    long_cell_count = 0
    delimiter = ","

    try:
        with file_path.open("r", encoding=encoding, newline="") as f:
            delimiter = _sniff_delimiter(f.read(_DELIMITER_SAMPLE_CHARS))
            f.seek(0)
            for i, row in enumerate(csv.reader(f, delimiter=delimiter)):
                if i == 0:
                    header = row
                    normalized_names = [_normalize_column_name(cell) for cell in header]
                    accumulators = [_ColumnAccumulator() for _ in header]
                    continue
                row_count += 1
                if len(row) == len(header):
                    consistent_count += 1
                for cell in row:
                    total_cell_count += 1
                    if len(cell) > MAX_CELL_LENGTH:
                        long_cell_count += 1
                for col_index in range(len(header)):
                    if col_index < len(row):
                        value = row[col_index].strip()
                        if value:
                            accumulators[col_index].add(value)
    except UnicodeDecodeError:
        return CsvValidationResult(is_valid=False, errors=["encoding_decode_failed"], encoding=encoding)

    if header is None:
        return CsvValidationResult(is_valid=False, errors=["empty_file"], encoding=encoding, delimiter=delimiter)

    errors: list[str] = []

    if any(not cell.strip() for cell in header):
        errors.append("header_has_empty_column_name")
    if len(set(normalized_names)) != len(normalized_names):
        errors.append("duplicate_column_names")
    if len(header) < MIN_COLUMNS:
        errors.append("too_few_columns")
    if row_count < MIN_ROWS:
        errors.append("too_few_rows")
    if row_count and consistent_count / row_count < MIN_COLUMN_COUNT_CONSISTENCY_RATIO:
        errors.append("inconsistent_column_count")
    if total_cell_count and long_cell_count / total_cell_count >= MAX_CELL_LENGTH_VIOLATION_RATIO:
        errors.append("cell_values_too_long")

    columns: list[ColumnInfo] = []
    for name, acc in zip(normalized_names, accumulators, strict=True):
        inferred_type, _ = acc.infer_type()
        columns.append(
            ColumnInfo(name=name, inferred_type=inferred_type, categorical_values=acc.categorical_values(inferred_type))
        )

    return CsvValidationResult(
        is_valid=not errors,
        errors=errors,
        encoding=encoding,
        delimiter=delimiter,
        row_count=row_count,
        columns=columns,
    )


def _detect_encoding(file_path: Path) -> str | None:
    """Detect encoding from a leading sample rather than the whole file.

    charset-normalizer scores candidate encodings by how "natural" the
    decoded text looks, which works fine off a sample; if the sample happens
    to end mid multi-byte-character, the real per-row read below still
    catches a genuine mismatch via ``encoding_decode_failed``.
    """
    with file_path.open("rb") as f:
        sample = f.read(_ENCODING_SAMPLE_BYTES)
    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass
    # Falls back past UTF-8 for the common Korean government/Excel export
    # case: CP949/EUC-KR.
    best_match = from_bytes(sample).best()
    return best_match.encoding if best_match else None


def _sniff_delimiter(sample: str) -> str:
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        return dialect.delimiter
    except csv.Error:
        return ","


_IDENTIFIER_INVALID_CHARS = re.compile(r"[^0-9a-zA-Z_가-힣]")
_REPEATED_UNDERSCORES = re.compile(r"_+")
_POSTGRES_IDENTIFIER_MAX_BYTES = 63


def _normalize_column_name(raw_name: str) -> str:
    """Sanitize a raw CSV header cell into a safe, unquoted Postgres identifier."""
    name = _IDENTIFIER_INVALID_CHARS.sub("_", raw_name.strip())
    name = _REPEATED_UNDERSCORES.sub("_", name).strip("_")
    if not name:
        name = "col"
    if name[0].isdigit():
        name = f"c_{name}"
    name = name.lower()
    while len(name.encode("utf-8")) > _POSTGRES_IDENTIFIER_MAX_BYTES:
        name = name[:-1]
    return name


_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d")


def _is_integer(value: str) -> bool:
    """Fast equivalent of ``^[+-]?\\d+$`` without regex overhead."""
    start = 1 if value[0] in "+-" else 0
    digits = value[start:]
    return bool(digits) and digits.isdigit()


def _is_decimal(value: str) -> bool:
    """Fast equivalent of ``^[+-]?\\d+\\.\\d+$`` without regex overhead."""
    start = 1 if value[0] in "+-" else 0
    int_part, dot, frac_part = value[start:].partition(".")
    return bool(dot) and bool(int_part) and bool(frac_part) and int_part.isdigit() and frac_part.isdigit()


_THOUSANDS_SEPARATED_RE = re.compile(r"^[+-]?\d{1,3}(,\d{3})*(\.\d+)?$")


def _strip_thousands_separators(value: str) -> str | None:
    """Digits-only form of a properly-grouped thousands number, or None.

    Requires strict 3-digit grouping ("155,300", "1,234,567.5") so a
    coincidentally comma-containing value that isn't really a number
    ("1,2,3") stays TEXT rather than being misread as one. Only checked when
    a comma is present — the vast majority of cells never pay for the regex.
    """
    if not _THOUSANDS_SEPARATED_RE.fullmatch(value):
        return None
    return value.replace(",", "")


def _looks_date_like(value: str) -> bool:
    """Cheap shape check so obviously-non-date text skips 3x strptime attempts.

    This is the actual bottleneck at scale: most columns are text (names,
    codes, categories), and every one of those cells used to pay for three
    failed strptime() calls (each raising and catching ValueError) before
    falling through to TEXT. A million-row file makes that add up fast.
    """
    length = len(value)
    if length == 8:
        return value.isdigit()
    if length == 10:
        return (
            value[4] == value[7]
            and value[4] in "-/"
            and value[0:4].isdigit()
            and value[5:7].isdigit()
            and value[8:10].isdigit()
        )
    return False


def _classify_value(value: str) -> str:
    if _is_integer(value):
        return "INTEGER"
    if _is_decimal(value):
        return "NUMERIC"
    if "," in value:
        stripped = _strip_thousands_separators(value)
        if stripped is not None:
            return "INTEGER" if _is_integer(stripped) else "NUMERIC"
    if _looks_date_like(value):
        for date_format in _DATE_FORMATS:
            try:
                datetime.strptime(value, date_format)
                return "DATE"
            except ValueError:
                continue
    return "TEXT"


def _value_matches_type(value: str, inferred_type: str) -> bool:
    """Would this raw value actually be accepted by the column's inferred type?

    infer_type() tolerates up to 10% minority noise (MIN_TYPE_CONSISTENCY_RATIO)
    and still picks the dominant type for the whole column — a "-" placeholder
    in an otherwise-NUMERIC column, say. Those noise values get coerced to
    NULL at insert time (table_builder._normalize_cell) rather than actually
    stored, so they shouldn't show up as a candidate categorical value either.
    """
    kind = _classify_value(value)
    if inferred_type in ("INTEGER", "BIGINT"):
        return kind == "INTEGER"
    if inferred_type == "NUMERIC":
        return kind in ("INTEGER", "NUMERIC")
    if inferred_type == "DATE":
        return kind == "DATE"
    return True  # VARCHAR/TEXT — no type constraint to violate


class _ColumnAccumulator:
    """Running per-column type stats, built one value at a time.

    Replaces collecting every column value into a list purely to run
    ``max()``/count aggregations over it once at the end — same result, only
    the current running totals are kept in memory (O(columns), not O(rows)).
    """

    __slots__ = ("counts", "non_empty_count", "max_length", "max_int_abs", "_distinct_values")

    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.non_empty_count = 0
        self.max_length = 0
        self.max_int_abs = 0
        # Capped a value over the limit so overflow is a length check, not a
        # separate counter — once it overflows we stop adding (nothing left
        # to gain) and treat the column as not categorical.
        self._distinct_values: set[str] | None = set()

    def add(self, value: str) -> None:
        self.non_empty_count += 1
        self.max_length = max(self.max_length, len(value))
        kind = _classify_value(value)
        self.counts[kind] = self.counts.get(kind, 0) + 1
        if kind == "INTEGER":
            digits = value.replace(",", "") if "," in value else value
            self.max_int_abs = max(self.max_int_abs, abs(int(digits)))
        if self._distinct_values is not None and len(self._distinct_values) <= MAX_CATEGORICAL_VALUES:
            self._distinct_values.add(value)
            if len(self._distinct_values) > MAX_CATEGORICAL_VALUES:
                self._distinct_values = None

    def categorical_values(self, inferred_type: str) -> tuple[str, ...] | None:
        """Sorted distinct values matching inferred_type, or None when not low-cardinality.

        Requires actual repetition (distinct count below the non-empty
        count), not just a small dataset happening to have few rows — a
        5-row file where every value differs isn't a category, it just
        hasn't been given the chance to repeat yet. Values that don't match
        the column's own inferred type (see _value_matches_type) are dropped
        first, so a stray "-" in a NUMERIC column doesn't show up as one of
        "the" values.
        """
        if not self._distinct_values:
            return None
        valid = {v for v in self._distinct_values if _value_matches_type(v, inferred_type)}
        if len(valid) < 2 or len(valid) >= self.non_empty_count:
            return None
        return tuple(sorted(valid))

    def infer_type(self) -> tuple[str, float]:
        """Return (sql_type, dominant_type_ratio) for this column's non-empty values."""
        if not self.non_empty_count:
            return "TEXT", 1.0

        # INTEGER and NUMERIC are both valid numbers — an average column
        # naturally mixes whole numbers ("10", when it divides evenly) with
        # decimals ("6.6667", when it doesn't). Count them as one bucket so a
        # column like that isn't flagged as type-inconsistent just because
        # some rows happened to divide evenly.
        numeric_count = self.counts.get("INTEGER", 0) + self.counts.get("NUMERIC", 0)
        buckets = {
            "NUMERIC": numeric_count,
            "DATE": self.counts.get("DATE", 0),
            "TEXT": self.counts.get("TEXT", 0),
        }
        dominant_bucket, dominant_count = max(buckets.items(), key=lambda item: item[1])
        ratio = dominant_count / self.non_empty_count

        # No single type covers enough of the column (e.g. a code column that
        # holds "202401" for some record kinds and "20대" for others in a
        # long-format stats table). Rejecting the file would block legitimate
        # data, and every value is storable as text without loss, so fall
        # back to VARCHAR instead of coercing the minority to NULL.
        if ratio < MIN_TYPE_CONSISTENCY_RATIO:
            return self._varchar_type(), 1.0

        if dominant_bucket == "NUMERIC":
            if self.counts.get("NUMERIC", 0) > 0:
                return "NUMERIC", ratio
            # Every numeric value here parsed as a plain integer. Postgres's
            # INTEGER only holds up to ~2.1 billion, which a running-total
            # ("합계") column can realistically exceed — use BIGINT instead
            # whenever any value would overflow it.
            if self.max_int_abs > _POSTGRES_INT4_MAX:
                return "BIGINT", ratio
            return "INTEGER", ratio
        if dominant_bucket == "TEXT":
            return self._varchar_type(), ratio
        return "DATE", ratio

    def _varchar_type(self) -> str:
        return f"VARCHAR({min(max(self.max_length * 2, 50), 255)})"
