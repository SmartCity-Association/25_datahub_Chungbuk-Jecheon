"""Typo rewrite and no-hit fallback graph nodes."""

from __future__ import annotations

from common.logging import get_logger

from app.graphs.nodes.prompting import prompt_bundle_from_state
from app.graphs.parsing import _parse_judge_score
from app.graphs.state import RagState
from app.prompts.base import PromptBundle

logger = get_logger(__name__)

_JAMO_START = "\u3131"
_JAMO_END = "\u3163"
_TYPO_JAMO_THRESHOLD = 0.15


def _has_too_many_jamo(text: str) -> bool:
    """Return ``True`` when the standalone jamo ratio exceeds the threshold."""
    if not text:
        return False
    jamo_count = sum(1 for ch in text if _JAMO_START <= ch <= _JAMO_END)
    return (jamo_count / len(text)) > _TYPO_JAMO_THRESHOLD


def typo_rewrite(state: RagState, *, prompts: PromptBundle) -> RagState:
    """Pre-embedding typo correction (ported from rag-api ``rewrite_query_node``)."""
    prompts = prompt_bundle_from_state(state, prompts)
    question = state.get("question", "")
    if not _has_too_many_jamo(question):
        return {}

    emit = state.get("emit_phase")
    if emit is not None:
        emit("typo_rewrite", None)

    llm = state["llm"]
    if not prompts.typo_rewrite_prompt.strip():
        raise ValueError("Missing external template for typo_rewrite")
    prompt_text = prompts.typo_rewrite_prompt.format(question=question)
    raw = llm.chat([{"role": "user", "content": prompt_text}])
    rewritten = raw.strip().strip('"').strip("'").strip()
    if not rewritten:
        rewritten = question

    logger.info(
        "typo_rewrite",
        original=question,
        rewritten=rewritten,
    )
    return {"question": rewritten}


def rag_fallback_node(state: RagState, *, prompts: PromptBundle) -> RagState:
    """검색 또는 관련도 필터링 후 근거 문서가 없을 때 fallback을 구성합니다."""
    prompts = prompt_bundle_from_state(state, prompts)
    history = state.get("history") or []
    question = state.get("original_question") or state.get("question", "")
    hint = (
        prompts.fallback_regenerate_hint_prompt
        if state.get("regenerate_hint_active")
        else ""
    )
    messages: list[dict] = [
        {"role": "system", "content": f"{hint}{prompts.rag_fallback_prompt}"}
    ]
    messages.extend(history)
    messages.append({"role": "user", "content": question})

    emit = state.get("emit_phase")
    if emit is not None:
        emit("rag_fallback", None)

    return {
        "messages": messages,
        "hits": [],
        "is_fallback": True,
    }


def fallback_safety_check(
    state: RagState, *, prompts: PromptBundle
) -> RagState:
    """Judge a no-hit fallback answer for transparency and caution."""
    from app.config import settings

    prompts = prompt_bundle_from_state(state, prompts)
    llm = state["llm"]
    question = state.get("original_question") or state.get("question", "")
    answer = state.get("answer", "")
    prompt_text = prompts.fallback_safety_judge_prompt.format(
        question=question,
        answer=answer,
    )
    raw = llm.chat([{"role": "user", "content": prompt_text}], state.get("token_save", False))
    score = _parse_judge_score(raw)
    return {
        "fallback_safety_score": score,
        "fallback_safety_ok": score >= settings.hallucination_threshold,
    }


def fallback_regenerate_hint(state: RagState) -> RagState:
    """Arm a second fallback generation attempt."""
    count = state.get("regenerate_count", 0) + 1
    return {
        "regenerate_count": count,
        "regenerate_hint_active": True,
        "buffered_tokens": [],
    }
