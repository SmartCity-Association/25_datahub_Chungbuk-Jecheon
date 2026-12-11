"""A JOIN policy derived from the model's SQL and the actual table grain."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class JoinPolicy:
    """Backend-verified tables, key mapping and cardinality, never a preset pair."""

    one_table: str
    many_table: str
    keys: tuple[str, ...]
    many_keys: tuple[str, ...] = ()
    one_to_one: bool = False

    @property
    def key_pairs(self) -> tuple[tuple[str, str], ...]:
        return tuple(zip(self.keys, self.many_keys or self.keys, strict=True))
