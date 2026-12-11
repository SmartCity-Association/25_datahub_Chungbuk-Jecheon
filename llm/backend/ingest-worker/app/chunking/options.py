"""Chunking runtime options."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ChunkingOptions:
    chunk_strategy: str
    chunk_strategy_version: str
    semantic_threshold: float
    semantic_min_chunk_size: int
