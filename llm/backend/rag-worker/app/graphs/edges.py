"""Conditional-edge decision functions for rag-worker graphs."""

from __future__ import annotations

from app.graphs.state import RagState


def _decide_after_input_guard(state: RagState) -> str:
    """Route after ``input_guard``: ``block`` for unsafe input, else ``continue``."""
    if state.get("input_safe", True):
        return "continue"
    return "block"


def _decide_after_analyze(state: RagState) -> str:
    """Route after ``analyze`` by classified intent."""
    intent = (state.get("intent") or "rag").lower()
    if intent == "general":
        return "general"
    if intent == "nl2sql":
        return "nl2sql"
    return "rag"


def _decide_after_dataset_candidates(state: RagState) -> str:
    if state.get("nl2sql_status") == "not_found":
        return "rag"
    return "match" if state.get("nl2sql_status") == "candidates_ready" else "finish"


def _decide_after_dataset_match(state: RagState) -> str:
    if state.get("nl2sql_status") in {"not_found", "ambiguous"}:
        return "rag"
    return "generate_sql" if state.get("nl2sql_status") == "matched" else "finish"


def _decide_after_sql_generate(state: RagState) -> str:
    if state.get("nl2sql_status") in {"unsupported", "rejected", "ambiguous"}:
        return "rag"
    return "validate" if state.get("nl2sql_status") == "sql_generated" else "finish"


def _decide_after_sql_validate(state: RagState) -> str:
    if state.get("nl2sql_status") == "rejected":
        return "rag"
    return "execute" if state.get("nl2sql_status") == "validated" else "finish"


def _decide_after_sql_execute(state: RagState) -> str:
    if state.get("nl2sql_status") == "empty":
        return "rag"
    return "generate" if state.get("nl2sql_status") == "success" else "finish"


def _decide_after_retrieve(state: RagState) -> str:
    """Route after ``retrieve``: ``rerank`` when hits exist, fallback otherwise."""
    hits = state.get("hits") or []
    if hits:
        return "rerank"
    return "rag_fallback"


def _decide_after_generate(state: RagState) -> str:
    """Route answers to the path-specific post-generation judge."""
    if state.get("is_fallback"):
        return "fallback_safety_check"
    if (state.get("intent") or "").lower() == "nl2sql":
        return "nl2sql_verify"
    if (state.get("intent") or "").lower() == "general":
        return "finalize"
    return "hallucination_check"


def _decide_after_relevance(state: RagState) -> str:
    """관련 문서가 없으면 재검색하고, 재검색 한도에 도달하면 fallback합니다."""
    from app.config import settings

    if state.get("relevance_ok"):
        return "pack"
    if state.get("rewrite_count", 0) >= settings.rewrite_max:
        return "rag_fallback"
    return "rewrite"


def _decide_after_hallucination(state: RagState) -> str:
    """``hallucination_check`` 이후 분기 처리: ``finalize`` 또는 ``regenerate``."""
    from app.config import settings

    if state.get("hallucination_ok"):
        return "finalize"
    if state.get("regenerate_count", 0) >= settings.regenerate_max:
        return "finalize"
    return "regenerate"


def _decide_after_fallback_safety(state: RagState) -> str:
    """Route after ``fallback_safety_check``: accept or regenerate fallback."""
    from app.config import settings

    if state.get("fallback_safety_ok"):
        return "finalize"
    if state.get("regenerate_count", 0) >= settings.regenerate_max:
        return "finalize"
    return "regenerate"
