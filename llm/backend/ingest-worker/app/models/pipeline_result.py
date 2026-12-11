from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from app.models.chunks import ChunkRecord
from app.models.metadata import DocumentMetadata
from app.models.nodes import ParsedNode


@dataclass(slots=True)
class PipelineResult:
    metadata: DocumentMetadata
    nodes: list[ParsedNode]
    chunks: list[ChunkRecord]
    timings_ms: dict[str, int] = field(default_factory=dict)

    def to_dict(self, *, include_nodes: bool = False) -> dict[str, Any]:
        payload = {
            "metadata": asdict(self.metadata),
            "chunk_count": len(self.chunks),
            "chunks": [asdict(chunk) for chunk in self.chunks],
            "timings_ms": self.timings_ms,
        }
        if include_nodes:
            payload["nodes"] = [asdict(node) for node in self.nodes]
        return payload
