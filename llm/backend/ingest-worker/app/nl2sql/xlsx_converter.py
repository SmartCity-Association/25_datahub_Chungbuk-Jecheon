"""Convert an uploaded .xlsx workbook into a CSV file for the NL2SQL pipeline.

Lets an xlsx upload ride the exact same validate -> create table -> insert
metadata pipeline as a native CSV upload, without csv_validator (or anything
downstream of it) needing to know xlsx exists. Only the first worksheet is
converted — a dataset table is one flat table, so a multi-sheet workbook only
contributes its first sheet.

Independent of app.parsers.tabular_parser (the RAG chunking parser for the
retired non-PDF path): that module builds ParsedNode text blocks for chunking,
this one builds a plain CSV file for structural validation and bulk insert.
"""

from __future__ import annotations

import csv
import os
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException


class XlsxConversionError(Exception):
    """Raised when a file cannot be opened as an xlsx workbook.

    Covers corrupt files, encrypted workbooks, and files that only carry a
    ``.xlsx`` extension without actually being one (e.g. a CSV renamed by
    mistake) — none of these are structural CSV problems, so they don't
    belong in ``CsvValidationResult.errors``.
    """


def convert_xlsx_to_csv(xlsx_path: Path, csv_path: Path | None = None) -> Path:
    """Write the first worksheet of ``xlsx_path`` out as a CSV file.

    Returns the path written to. When ``csv_path`` is not given, a new temp
    file is created; the caller owns cleanup, same as any other temp ingest
    file.
    """
    try:
        workbook = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError) as exc:
        raise XlsxConversionError(f"Could not open {xlsx_path.name} as an xlsx workbook: {exc}") from exc
    try:
        worksheet = workbook.worksheets[0]
        destination = csv_path or _default_destination(xlsx_path)
        with destination.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            for row in worksheet.iter_rows(values_only=True):
                writer.writerow([_format_cell(value) for value in row])
        return destination
    finally:
        workbook.close()


def _default_destination(xlsx_path: Path) -> Path:
    fd, name = tempfile.mkstemp(prefix=f"{xlsx_path.stem}_", suffix=".csv")
    os.close(fd)
    return Path(name)


def _format_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        if value.time() == datetime.min.time():
            return value.date().isoformat()
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
