"""Source projection and highlight helpers for graph finalization."""

from __future__ import annotations

import re

#: Matches tokens for highlight extraction: Korean syllables, Latin
#: letters, digits, underscores. 2+ character matches only.
_HIGHLIGHT_TOKEN_RE = re.compile(r"[\w가-힣]{2,}")

# LLM이 문서로 답변할 수 없다고 명시한 경우, 검색 hit를 근거로
# 노출하면 실제 답변을 뒷받침한 문서로 오해할 수 있다. 띄어쓰기 차이와
_UNANSWERABLE_RESPONSE_RE = re.compile(
    r"답변\s*(?:을)?\s*(?:(?:해\s*)?드릴\s*|할\s*)?수(?:가)?\s*없습니다"
)


def _is_unanswerable_response(answer: str) -> bool:
    """문서 근거로 답변할 수 없다는 응답인지 확인합니다."""
    return bool(answer and _UNANSWERABLE_RESPONSE_RE.search(answer))


def _extract_answer_span(answer: str, chunk_content: str, *, window: int) -> str | None:
    """답변 본문에서 이 chunk와 가장 밀접하게 겹치는 구간을,
    answer의 '가공 없는 substring'으로 반환한다.
    겹치는 토큰이 하나도 없으면 None (각주/하이라이트 대상 아님)."""
    if not answer or not chunk_content:
        return None

    # 답변 쪽이 아니라 chunk 쪽 토큰을 기준으로 답변에서 밀집 구간을 찾는다.
    tokens = {t for t in _HIGHLIGHT_TOKEN_RE.findall(chunk_content.lower())}
    if not tokens:
        return None

    lower = answer.lower()
    density = [0] * len(lower)
    for tok in tokens:
        start = 0
        while True:
            idx = lower.find(tok, start)
            if idx < 0:
                break
            density[idx] += 1
            start = idx + 1

    if not any(density):
        return None  # 미겹침 → 각주 없음

    # 답변이 window보다 짧으면 전체를 그대로 반환(clamp). 장식 없음.
    if len(answer) <= window:
        return answer

    best_pos = 0
    running = sum(density[:window])
    best_score = running
    for i in range(1, len(lower) - window + 1):
        running += density[i + window - 1] - density[i - 1]
        if running > best_score:
            best_score = running
            best_pos = i

    return answer[best_pos : best_pos + window]  # 순수 substring


def _extract_highlight(content: str, question: str, *, window: int) -> str | None:
    """``content`` 내에서 질문 토큰과 가장 밀집하게 겹치는 구간을 선택."""
    if not content:
        return None
    if len(content) <= window:
        return None

    tokens = {t for t in _HIGHLIGHT_TOKEN_RE.findall(question.lower())}
    if not tokens:
        snippet = content[:window].rstrip()
        return f"{snippet}…"

    lower = content.lower()
    hits_density = [0] * len(lower)
    for tok in tokens:
        start = 0
        while True:
            idx = lower.find(tok, start)
            if idx < 0:
                break
            hits_density[idx] += 1
            start = idx + 1

    if not any(hits_density):
        snippet = content[:window].rstrip()
        return f"{snippet}…"

    best_pos = 0
    running = sum(hits_density[:window])
    best_score = running
    for i in range(1, len(lower) - window + 1):
        running += hits_density[i + window - 1] - hits_density[i - 1]
        if running > best_score:
            best_score = running
            best_pos = i

    pad = 20
    start = max(0, best_pos - pad)
    end = min(len(content), best_pos + window + pad)
    snippet = content[start:end].strip()
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(content) else ""
    return f"{prefix}{snippet}{suffix}"


def _build_sources(hits: list[dict], answer: str = "") -> list[dict]:
    """공통 hits를 chat-api가 소비하는 source wire schema로 변환합니다.

    highlighted_content는 원문이 아니라 '답변 본문의 조각'을 담는다.
    (겹침이 없으면 None) 프론트가 이 값을 본문에서 찾아 각주를 삽입한다.
    """
    from app.config import settings

    if _is_unanswerable_response(answer):
        return []

    return [
        {
            "chunk_id": h.get("chunk_id", ""),
            "document_id": h.get("document_id", ""),
            "document_title": h.get("document_title", ""),
            "page_number": h.get("page_number"),
            "chunk_content": h.get("content", ""),
            "highlighted_content": (
                None
                if len(h.get("content", "")) <= settings.highlight_window_chars
                else _extract_answer_span(
                    answer,
                    h.get("content", ""),
                    window=settings.highlight_window_chars,
                )
            ),
            "similarity_score": h.get("score", 0.0),
            "source_url": h.get("source_url"),
            "section_title": h.get("section_title"),
            "is_table": h.get("is_table", False),
            "keywords": h.get("keywords", []),
        }
        for h in hits
    ]
