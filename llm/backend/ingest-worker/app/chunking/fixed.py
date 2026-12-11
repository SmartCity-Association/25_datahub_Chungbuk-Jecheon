"""Fixed-size fallback splitter.

This module is not part of the normal RL-121 semantic path. It is the final
same-collection fallback when semantic and recursive chunking cannot complete.
"""

from __future__ import annotations


def split_fixed(text: str, *, size: int, overlap: int) -> list[str]:
    stripped = text.strip()
    if not stripped:
        return []
    if len(stripped) <= size:
        return [stripped]

    chunks: list[str] = []
    start = 0
    step = max(1, size - overlap)
    while start < len(stripped):
        chunk = stripped[start : start + size].strip()
        if chunk:
            chunks.append(chunk)
        start += step
    return chunks
