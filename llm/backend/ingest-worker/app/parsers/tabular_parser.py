"""CSV, XLS, XLSX 같은 구조화/table 데이터를 파싱합니다."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

from app.models.nodes import ParsedNode

_CSV_ENCODINGS = ("utf-8-sig", "utf-8", "cp949", "euc-kr")
_MAX_ROWS_PER_TABLE_NODE = 1000


def parse_tabular(file_path: Path) -> list[ParsedNode]:
    nodes, _metadata = parse_tabular_with_metadata(file_path)
    return nodes


def parse_tabular_with_metadata(file_path: Path) -> tuple[list[ParsedNode], dict]:
    ext = file_path.suffix.lower()
    if ext == ".csv":
        nodes, metadata = _parse_csv(file_path)
        return nodes, {"parser": "tabular", "format": "csv", **metadata}
    if ext == ".xls":
        nodes, metadata = _parse_xls(file_path)
        return nodes, {"parser": "tabular", "format": "xls", **metadata}
    if ext == ".xlsx":
        nodes, metadata = _parse_xlsx(file_path)
        return nodes, {"parser": "tabular", "format": "xlsx", **metadata}
    raise ValueError(f"Unsupported tabular format: {ext}")


def _parse_csv(file_path: Path) -> tuple[list[ParsedNode], dict]:
    import csv

    nodes: list[ParsedNode] = []
    text, encoding, used_replacement = _read_csv_text(file_path)
    reader = csv.reader(StringIO(text, newline=""))
    header: list[str] = []
    header_line = ""
    group_rows: list[str] = []
    group_row_start: int | None = None
    data_row_count = 0
    nonempty_row_count = 0
    for i, row in enumerate(reader):
        line = _row_to_line(row)
        if not line:
            continue
        nonempty_row_count += 1
        if i == 0:
            header = [cell.strip() for cell in row if cell.strip()]
            header_line = _row_to_line(header)
            group_rows.append(header_line)
            continue
        data_row_count += 1
        if group_row_start is None:
            group_row_start = data_row_count
        group_rows.append(line)
        if len(group_rows) - 1 >= _MAX_ROWS_PER_TABLE_NODE:
            _append_table_node(
                nodes,
                group_rows,
                header=header,
                row_start=group_row_start,
                row_end=data_row_count,
                table_id=file_path.stem,
            )
            group_rows = [header_line]
            group_row_start = None
    if group_rows:
        _append_table_node(
            nodes,
            group_rows,
            header=header,
            row_start=group_row_start,
            row_end=data_row_count if group_row_start is not None else None,
            table_id=file_path.stem,
        )
    return nodes, {
        "csv_encoding": encoding,
        "csv_encoding_replacement": used_replacement,
        "row_count": data_row_count,
        "nonempty_row_count": nonempty_row_count,
        "column_count": len(header),
    }


def _parse_xlsx(file_path: Path) -> tuple[list[ParsedNode], dict]:
    import openpyxl

    wb = openpyxl.load_workbook(file_path, read_only=True)
    nodes: list[ParsedNode] = []
    row_count = 0
    sheet_count = len(wb.worksheets)
    for ws in wb.worksheets:
        header_row: list[str] = []
        header_line = ""
        group_rows: list[str] = []
        group_row_start: int | None = None
        sheet_data_row_count = 0
        for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
            line = _row_to_line(str(c) for c in row if c is not None)
            if not line.strip():
                continue
            if row_idx == 0:
                header_row = [str(c).strip() for c in row if c is not None]
                header_line = _row_to_line(header_row)
                group_rows.append(line)
                continue
            sheet_data_row_count += 1
            row_count += 1
            if group_row_start is None:
                group_row_start = sheet_data_row_count
            group_rows.append(line)
            if len(group_rows) - 1 >= _MAX_ROWS_PER_TABLE_NODE:
                _append_table_node(
                    nodes,
                    group_rows,
                    header=header_row,
                    row_start=group_row_start,
                    row_end=sheet_data_row_count,
                    table_id=ws.title,
                )
                group_rows = [header_line]
                group_row_start = None
        if group_rows:
            _append_table_node(
                nodes,
                group_rows,
                header=header_row,
                row_start=group_row_start,
                row_end=sheet_data_row_count if group_row_start is not None else None,
                table_id=ws.title,
            )
    wb.close()
    return nodes, {"row_count": row_count, "sheet_count": sheet_count}


def _parse_xls(file_path: Path) -> tuple[list[ParsedNode], dict]:
    import xlrd

    wb = xlrd.open_workbook(str(file_path), on_demand=True)
    nodes: list[ParsedNode] = []
    row_count = 0
    sheet_count = getattr(wb, "nsheets", len(wb.sheets()))
    try:
        for sheet in wb.sheets():
            sheet_name = getattr(sheet, "name", "sheet")
            header_row: list[str] = []
            header_line = ""
            group_rows: list[str] = []
            group_row_start: int | None = None
            sheet_data_row_count = 0
            for row_idx in range(sheet.nrows):
                row_values = [_xls_cell_text(cell, wb.datemode, xlrd) for cell in sheet.row(row_idx)]
                line = " | ".join(value for value in row_values if value)
                if not line.strip():
                    continue
                if row_idx == 0:
                    header_row = row_values
                    header_line = _row_to_line(header_row)
                    group_rows.append(line)
                    continue
                sheet_data_row_count += 1
                row_count += 1
                if group_row_start is None:
                    group_row_start = sheet_data_row_count
                group_rows.append(line)
                if len(group_rows) - 1 >= _MAX_ROWS_PER_TABLE_NODE:
                    _append_table_node(
                        nodes,
                        group_rows,
                        header=header_row,
                        row_start=group_row_start,
                        row_end=sheet_data_row_count,
                        table_id=sheet_name,
                    )
                    group_rows = [header_line]
                    group_row_start = None
            if group_rows:
                _append_table_node(
                    nodes,
                    group_rows,
                    header=header_row,
                    row_start=group_row_start,
                    row_end=sheet_data_row_count if group_row_start is not None else None,
                    table_id=sheet_name,
                )
    finally:
        wb.release_resources()
    return nodes, {"row_count": row_count, "sheet_count": sheet_count}


def _read_csv_text(file_path: Path) -> tuple[str, str, bool]:
    raw = file_path.read_bytes()
    for encoding in _CSV_ENCODINGS:
        try:
            return raw.decode(encoding), encoding, False
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8", True


def _row_to_line(row) -> str:  # noqa: ANN001
    return " | ".join(str(cell).strip() for cell in row if str(cell).strip())


def _append_table_node(
    nodes: list[ParsedNode],
    rows: list[str],
    *,
    header: list[str],
    row_start: int | None,
    row_end: int | None,
    table_id: str,
) -> None:
    if not any(row.strip() for row in rows):
        return
    nodes.append(
        ParsedNode(
            text="\n".join(rows),
            node_type="table",
            table_id=table_id,
            table_columns=header,
            row_start=row_start,
            row_end=row_end,
        )
    )


def _xls_cell_text(cell, datemode: int, xlrd_module) -> str:  # noqa: ANN001
    if cell.ctype in {xlrd_module.XL_CELL_EMPTY, xlrd_module.XL_CELL_BLANK}:
        return ""
    if cell.ctype == xlrd_module.XL_CELL_DATE:
        try:
            value = xlrd_module.xldate_as_datetime(cell.value, datemode)
            return value.isoformat(sep=" ", timespec="seconds").strip()
        except Exception:
            return str(cell.value).strip()
    if isinstance(cell.value, float) and cell.value.is_integer():
        return str(int(cell.value))
    return str(cell.value).strip()
