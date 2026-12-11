"""Text splitting strategies for chunking.

Provides multiple strategies depending on document type:
  - paragraph-based (default): merge paragraphs up to size, sliding window fallback
  - article-based: split on 제N조 boundaries (법률/지침서)
  - table-preserving: keep tables intact, split large tables by row groups
"""

from __future__ import annotations

import re
from dataclasses import dataclass


def split_text(text: str, *, size: int, overlap: int) -> list[str]:
    """Default paragraph-based splitting with sliding window fallback."""
    if len(text) <= size:
        return [text]
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > size:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(_sliding_window(paragraph, size=size, overlap=overlap))
            continue
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= size:
            current = candidate
        else:
            chunks.append(current.strip())
            current = paragraph
    if current:
        chunks.append(current.strip())
    return chunks


def split_by_articles(text: str, *, size: int, overlap: int) -> list[str]:
    """Split text on article boundaries (제N조) for regulation documents.

    Each article becomes its own chunk. If an article exceeds ``size``,
    it falls back to paragraph-based splitting within that article.
    """
    pattern = r"(?=제\s*\d+\s*조)"
    segments = re.split(pattern, text)
    segments = [s.strip() for s in segments if s.strip()]

    if not segments:
        return split_text(text, size=size, overlap=overlap)

    chunks: list[str] = []
    current = ""
    for segment in segments:
        if len(segment) > size:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(split_text(segment, size=size, overlap=overlap))
            continue
        candidate = f"{current}\n\n{segment}".strip() if current else segment
        if len(candidate) <= size:
            current = candidate
        else:
            chunks.append(current.strip())
            current = segment
    if current:
        chunks.append(current.strip())
    return chunks


@dataclass(frozen=True, slots=True)
class TableSplitPart:
    text: str
    row_start: int | None = None
    row_end: int | None = None


def split_table(
    text: str,
    *,
    size: int,
    header_lines: int = 1,
    max_rows: int | None = None,
    overlap_rows: int = 0,
) -> list[str]:
    """Split tabular text while repeating the header in each chunk.

    Used for statistics/CSV data to preserve context across chunks.
    """
    return [
        part.text
        for part in split_table_with_metadata(
            text,
            size=size,
            header_lines=header_lines,
            max_rows=max_rows,
            overlap_rows=overlap_rows,
        )
    ]


def split_table_with_metadata(
    text: str,
    *,
    size: int,
    header_lines: int = 1,
    max_rows: int | None = None,
    overlap_rows: int = 0,
    row_start: int | None = None,
) -> list[TableSplitPart]:
    """Split tabular text and keep the source row range for each chunk."""
    lines = text.splitlines()
    if len(lines) <= header_lines:
        return [TableSplitPart(text=text)] if text.strip() else []

    header = "\n".join(lines[:header_lines])
    data_lines = lines[header_lines:]

    if len(text) <= size and (max_rows is None or len(data_lines) <= max_rows):
        return [
            TableSplitPart(
                text=text,
                row_start=row_start if data_lines else None,
                row_end=_row_end(row_start, len(data_lines)),
            )
        ]

    max_rows = max_rows if max_rows and max_rows > 0 else None
    overlap_rows = max(0, overlap_rows)
    chunks: list[TableSplitPart] = []
    current_lines: list[str] = []
    current_len = len(header) + 1
    current_start_offset = 0

    for row_offset, line in enumerate(data_lines):
        line_len = len(line) + 1
        too_long = current_len + line_len > size
        too_many_rows = max_rows is not None and len(current_lines) >= max_rows
        if (too_long or too_many_rows) and current_lines:
            chunks.append(
                _build_table_part(
                    header=header,
                    lines=current_lines,
                    row_start=row_start,
                    start_offset=current_start_offset,
                )
            )
            if overlap_rows:
                overlap = current_lines[-overlap_rows:]
                current_start_offset = row_offset - len(overlap)
                current_lines = list(overlap)
                current_len = len(header) + 1 + sum(len(item) + 1 for item in current_lines)
            else:
                current_lines = []
                current_len = len(header) + 1
                current_start_offset = row_offset
        current_lines.append(line)
        current_len += line_len

    if current_lines:
        chunks.append(
            _build_table_part(
                header=header,
                lines=current_lines,
                row_start=row_start,
                start_offset=current_start_offset,
            )
        )

    return chunks


def _build_table_part(
    *,
    header: str,
    lines: list[str],
    row_start: int | None,
    start_offset: int,
) -> TableSplitPart:
    chunk_text = header + "\n" + "\n".join(lines)
    return TableSplitPart(
        text=chunk_text.strip(),
        row_start=(row_start + start_offset) if row_start is not None else None,
        row_end=_row_end(row_start, start_offset + len(lines)),
    )


def _row_end(row_start: int | None, data_line_count: int) -> int | None:
    if row_start is None or data_line_count <= 0:
        return None
    return row_start + data_line_count - 1


def _sliding_window(text: str, *, size: int, overlap: int) -> list[str]:
    chunks = []
    start = 0
    step = max(1, size - overlap)
    while start < len(text):
        chunks.append(text[start : start + size].strip())
        start += step
    return [chunk for chunk in chunks if chunk]
