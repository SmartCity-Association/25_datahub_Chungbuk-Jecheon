"""Small parsing helpers shared by graph nodes."""

from __future__ import annotations

import re

from common.logging import get_logger

logger = get_logger(__name__)

_VALID_INTENTS: frozenset[str] = frozenset({"rag", "nl2sql", "general"})

#: Matches leading numbering / bullet markers the LLM may prefix
#: each suggestion with (e.g. ``"1. "``, ``"2) "``, ``"- "``, ``"• "``).
_FOLLOW_UP_PREFIX_RE = re.compile(r"^(?:[-•*]|\d+[.)])\s*")


def _parse_intent(raw: str) -> str:
    cleaned = raw.strip().lower()
    if cleaned in _VALID_INTENTS:
        return cleaned
    for token in _VALID_INTENTS:
        if token in cleaned:
            return token
    logger.warning("intent_parse_failed", raw=raw)
    return "rag"


def _parse_judge_score(raw: str) -> float:
    """판단 LLM의 응답에서 [0, 1] 범위의 부동 소수점을 추출합니다."""
    match = re.search(r"\d+\.\d+|\d+", raw)
    if not match:
        return 0.0
    try:
        value = float(match.group(0))
    except ValueError:
        return 0.0
    if value > 1.0:
        # Rescale the common "0~10" reply style to [0, 1].
        value = value / 10.0 if value <= 10.0 else 1.0
    return max(0.0, min(1.0, value))


def _parse_follow_ups(
    raw: str, *, max_items: int, max_chars: int, truncate: bool = True
) -> list[str]:
    """``raw`` 문자열을 정제된 후속 질문 리스트로 분리."""
    if not raw:
        return []

    out: list[str] = []
    for line in raw.splitlines():
        line = _FOLLOW_UP_PREFIX_RE.sub("", line).strip()
        # Strip one layer of wrapping quotes (straight or curly) so
        # models that reply with ``"질문?"`` produce clean strings.
        if (
            len(line) >= 2
            and line[0] == line[-1]
            and line[0] in ('"', "'", "“", "”")
        ):
            line = line[1:-1].strip()
        if not line:
            continue
        if len(line) > max_chars:
            if not truncate:
                continue
            line = line[:max_chars].rstrip()
        out.append(line)
        if len(out) >= max_items:
            break
    return out
