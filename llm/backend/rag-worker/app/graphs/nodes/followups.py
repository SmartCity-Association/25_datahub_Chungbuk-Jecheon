"""Follow-up suggestion graph node."""

from __future__ import annotations

import json

from common.logging import get_logger

from app.graphs.nodes.prompting import prompt_bundle_from_state
from app.graphs.parsing import _parse_follow_ups
from app.graphs.state import RagState
from app.prompts.base import PromptBundle
from app.telemetry import telemetry

logger = get_logger(__name__)


def _nl2sql_follow_up_context(state: RagState) -> str:
    """Use the current role-filtered catalog without making another DB call."""
    from app.config import settings

    dataset = state.get("matched_dataset") or {}
    status = state.get("nl2sql_status") or "unknown"
    context = {
        "status": status,
        "matched_dataset": (
            {
                key: dataset.get(key)
                for key in ("document_title", "description", "column_list", "allowed_columns")
            }
            if dataset
            else None
        ),
        "available_datasets": (
            []
            if dataset
            else [
                {"document_title": item.get("document_title"), "description": item.get("description")}
                for item in state.get("dataset_candidates") or []
            ]
        ),
    }
    selected = state.get("matched_datasets") or []
    if len(selected) == 2:
        context["matched_datasets"] = [
            {key: item.get(key) for key in ("document_title", "description", "column_list", "allowed_columns")}
            for item in selected
        ]
        context["join_available"] = settings.nl2sql_join_enabled
    if status == "success":
        context["row_count"] = state.get("sql_row_count", 0)
        context["result_sample"] = (state.get("sql_result_data") or [])[:3]
    return json.dumps(context, ensure_ascii=False)


def suggest_follow_ups(
    state: RagState, *, prompts: PromptBundle
) -> RagState:
    """Plan 018 — 최대 ``follow_up_count``개의 후속 질문 생성."""
    from app.config import settings

    is_nl2sql = (state.get("intent") or "").lower() == "nl2sql"
    prompts = prompt_bundle_from_state(state, prompts)
    question = state.get("original_question") or state.get("question", "")
    answer = state.get("answer") or ""
    if not answer and not is_nl2sql:
        emit = state.get("emit_phase")
        if emit is not None:
            emit("follow_up", {"count": 0})
        return {"follow_up_questions": []}

    llm = state["llm"]
    max_chars = settings.nl2sql_follow_up_max_chars if is_nl2sql else settings.follow_up_max_chars
    try:
        if is_nl2sql:
            if not prompts.nl2sql_follow_up_prompt.strip():
                raise ValueError("NL2SQL follow-up prompt is missing")
            prompt_text = prompts.nl2sql_follow_up_prompt.format(
                question=question,
                answer=answer,
                context=_nl2sql_follow_up_context(state),
                max_questions=settings.follow_up_count,
                max_chars=max_chars,
            )
        else:
            prompt_text = prompts.follow_up_prompt.format(question=question, answer=answer)
        with telemetry.span(
            "rag_worker.node.follow_up",
            metadata={
                "node": "follow_up",
                "answer_length": len(answer),
                "intent": state.get("intent"),
                "nl2sql_status": state.get("nl2sql_status") if is_nl2sql else None,
            },
            model=getattr(llm, "model", None),
        ):
            raw = llm.chat([{"role": "user", "content": prompt_text}], state.get("token_save", False))
    except Exception as exc:
        logger.warning(
            "follow_up_llm_failed",
            error=str(exc),
            error_type=type(exc).__name__,
        )
        emit = state.get("emit_phase")
        if emit is not None:
            emit("follow_up", {"count": 0})
        return {"follow_up_questions": []}

    suggestions = _parse_follow_ups(
        raw,
        max_items=settings.follow_up_count,
        max_chars=max_chars,
        truncate=not is_nl2sql,
    )

    emit = state.get("emit_phase")
    if emit is not None:
        emit("follow_up", {"count": len(suggestions)})

    return {"follow_up_questions": suggestions}
