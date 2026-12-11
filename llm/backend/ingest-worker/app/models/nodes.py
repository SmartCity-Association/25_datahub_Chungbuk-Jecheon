from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

NodeType = Literal["paragraph", "table", "section", "page"]


@dataclass(slots=True)
class ParsedNode:
    text: str
    node_type: NodeType = "paragraph"
    page_number: int | None = None
    section_path: list[str] = field(default_factory=list)
    table_id: str | None = None
    table_columns: list[str] = field(default_factory=list)
    row_start: int | None = None
    row_end: int | None = None
    parser_confidence: float = 1.0
