"""Rerank candidates using an external model prompt."""

from __future__ import annotations

import json
import re

from common.prompt_files import prompt_directory, read_prompt_file

from app.config import settings
from app.providers.base import LLMProvider
from app.providers.reranker_base import RerankCandidate


class OpenAILLMReranker:
    """Cross-encoder-free reranker powered by the project LLM."""

    def __init__(self, *, llm: LLMProvider) -> None:
        self._llm = llm

    def rerank(
        self,
        query: str,
        candidates: list[RerankCandidate],
        *,
        top_n: int,
    ) -> list[RerankCandidate]:
        if not candidates:
            return []

        effective_top_n = min(top_n, len(candidates))
        rendered = "\n".join(
            f"[{i}] {c.get('content', '')[:500]}"
            for i, c in enumerate(candidates)
        )
        path = prompt_directory() / settings.tenant_id / "reranker.md"
        prompt = read_prompt_file(path).format(
            query=query,
            candidates=rendered,
            top_n=effective_top_n,
        )
        messages = [{"role": "user", "content": prompt}]

        try:
            raw = self._llm.chat(messages)
        except Exception:
            # LLM failed → degrade gracefully. The reranker is not
            # supposed to block the user from getting *some* answer.
            return _fallback(candidates, effective_top_n)

        ranking = _parse_ranking(raw, len(candidates))
        if not ranking:
            return _fallback(candidates, effective_top_n)

        ranking = ranking[:effective_top_n]
        out: list[RerankCandidate] = []
        for rank, idx in enumerate(ranking):
            score = (effective_top_n - rank) / effective_top_n
            entry = dict(candidates[idx])
            entry["score"] = float(score)
            out.append(entry)  # type: ignore[arg-type]
        return out


def _fallback(candidates: list[RerankCandidate], top_n: int) -> list[RerankCandidate]:
    """Keep the retrieval order, but normalise scores onto the rank scale."""
    effective = min(top_n, len(candidates))
    out: list[RerankCandidate] = []
    for rank, cand in enumerate(candidates[:effective]):
        entry = dict(cand)
        entry["score"] = (effective - rank) / effective
        out.append(entry)  # type: ignore[arg-type]
    return out


def _parse_ranking(raw: str, n_candidates: int) -> list[int]:
    """Pull ``ranking`` out of the LLM reply; return [] on any failure.

    Accepts either pure JSON or JSON embedded in Markdown fences.
    """
    # Strip common code-fence wrappers before decoding.
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except (json.JSONDecodeError, ValueError):
        return []
    ranking = data.get("ranking")
    if not isinstance(ranking, list):
        return []

    cleaned: list[int] = []
    seen: set[int] = set()
    for value in ranking:
        if not isinstance(value, int):
            continue
        if value < 0 or value >= n_candidates:
            continue
        if value in seen:
            continue
        seen.add(value)
        cleaned.append(value)
    return cleaned


__all__ = ["OpenAILLMReranker"]
