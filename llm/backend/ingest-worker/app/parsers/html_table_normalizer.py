"""parser 출력의 단순 HTML table을 Markdown table로 정규화합니다."""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser

_TABLE_RE = re.compile(r"<table\b[^>]*>.*?</table>", re.IGNORECASE | re.DOTALL)
_BR_MARKER = "\u0000BR\u0000"


def normalize_html_tables_to_markdown(text: str) -> str:
    """단순 HTML table block을 GitHub 스타일 Markdown table로 바꿉니다."""

    if "<table" not in text.lower():
        return text

    return _TABLE_RE.sub(_replace_table, text)


def _replace_table(match: re.Match[str]) -> str:
    table = _HtmlTableParser().parse(match.group(0))
    markdown = _table_to_markdown(table)
    return f"\n\n{markdown}\n\n" if markdown else match.group(0)


class _HtmlTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._cell_is_header = False
        self._header_cells: set[tuple[int, int]] = set()
        self._in_table = False

    def parse(self, html: str) -> _ParsedTable:
        self.feed(html)
        self.close()
        return _ParsedTable(rows=self.rows, header_cells=self._header_cells)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:  # noqa: ARG002
        tag = tag.lower()
        if tag == "table":
            self._in_table = True
        elif self._in_table and tag == "tr":
            self._row = []
        elif self._row is not None and tag in {"th", "td"}:
            self._cell = []
            self._cell_is_header = tag == "th"
        elif self._cell is not None and tag == "br":
            self._cell.append(_BR_MARKER)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"th", "td"} and self._row is not None and self._cell is not None:
            self._row.append(_clean_cell_text("".join(self._cell)))
            if self._cell_is_header:
                self._header_cells.add((len(self.rows), len(self._row) - 1))
            self._cell = None
            self._cell_is_header = False
        elif tag == "tr" and self._row is not None:
            if any(cell for cell in self._row):
                self.rows.append(self._row)
            self._row = None
        elif tag == "table":
            self._in_table = False

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


class _ParsedTable:
    def __init__(self, *, rows: list[list[str]], header_cells: set[tuple[int, int]]) -> None:
        self.rows = rows
        self.header_cells = header_cells


def _table_to_markdown(table: _ParsedTable) -> str:
    if not table.rows:
        return ""

    width = max(len(row) for row in table.rows)
    if width == 0:
        return ""

    rows = [_pad_row(row, width) for row in table.rows]
    header = rows[0]
    body = rows[1:]

    lines = [
        _format_row(header),
        _format_row(["---"] * width),
    ]
    lines.extend(_format_row(row) for row in body)
    return "\n".join(lines)


def _pad_row(row: list[str], width: int) -> list[str]:
    return [*row, *([""] * (width - len(row)))]


def _format_row(row: list[str]) -> str:
    return "| " + " | ".join(_escape_markdown_cell(cell) for cell in row) + " |"


def _clean_cell_text(value: str) -> str:
    parts = []
    for part in unescape(value).replace("\r", "\n").split(_BR_MARKER):
        cleaned = re.sub(r"\s+", " ", part).strip()
        if cleaned:
            parts.append(cleaned)
    return "<br>".join(parts)


def _escape_markdown_cell(value: str) -> str:
    return value.replace("|", r"\|")
