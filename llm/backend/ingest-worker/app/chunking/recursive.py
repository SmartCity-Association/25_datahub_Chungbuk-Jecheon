"""Recursive paragraph/article fallback splitter.

This module is the first same-collection fallback after semantic KURE chunking
fails for non-table nodes.
"""

from __future__ import annotations

import re


def split_recursive(text: str, *, size: int, overlap: int) -> list[str]:
    """Paragraph-first recursive splitting with a fixed-size final guard."""
    stripped = text.strip()
    if not stripped:
        return []
    if len(stripped) <= size:
        return [stripped]

    paragraphs = [p.strip() for p in stripped.split("\n\n") if p.strip()]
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
    """Legacy article-aware fallback for regulation-like documents."""
    segments = [segment.strip() for segment in re.split(r"(?=제\s*\d+\s*조)", text) if segment.strip()]
    if not segments:
        return split_recursive(text, size=size, overlap=overlap)

    chunks: list[str] = []
    current = ""
    for segment in segments:
        if len(segment) > size:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(split_recursive(segment, size=size, overlap=overlap))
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


def _sliding_window(text: str, *, size: int, overlap: int) -> list[str]:
    chunks = []
    start = 0
    step = max(1, size - overlap)
    while start < len(text):
        chunk = text[start : start + size].strip()
        if chunk:
            chunks.append(chunk)
        start += step
    return chunks
