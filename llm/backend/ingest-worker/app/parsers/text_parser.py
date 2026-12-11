from __future__ import annotations

from pathlib import Path

from app.models.nodes import ParsedNode


def parse_text(file_path: Path) -> list[ParsedNode]:
    return [ParsedNode(text=file_path.read_text(encoding="utf-8", errors="replace"))]
