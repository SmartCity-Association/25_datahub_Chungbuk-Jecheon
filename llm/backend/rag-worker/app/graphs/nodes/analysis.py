"""Analysis graph nodes."""

from __future__ import annotations

import json

from common.logging import get_logger

from app.graphs.nodes.prompting import prompt_bundle_from_state
from app.graphs.parsing import _parse_intent
from app.graphs.state import RagState
from app.nl2sql.catalog import list_dataset_intent_hints
from app.nl2sql.errors import Nl2SqlCatalogError
from app.prompts.base import PromptBundle
from app.telemetry import telemetry

logger = get_logger(__name__)


def _intent_user_message(question: str, dataset_hints: list[str]) -> str:
    if not dataset_hints:
        return question
    return json.dumps(
        {"question": question, "available_nl2sql_dataset_titles": dataset_hints},
        ensure_ascii=False,
    )


def analyze(state: RagState, *, prompts: PromptBundle) -> RagState:
    """Route explicit non-RAG requests directly; otherwise classify intent."""
    prompts = prompt_bundle_from_state(state, prompts)
    emit = state.get("emit_phase")
    if emit is not None:
        emit("analysis", None)

    question = state.get("question", "")
    retrieval_options = state.get("retrieval_options") or {}
    # The API always supplies is_rag (default false). Legacy worker callers
    # that omit the option retain the existing intent-classification flow.
    if retrieval_options.get("is_rag") is False:
        logger.info("analyze", intent="general", is_rag=False)
        telemetry.event(
            "rag_worker.intent.summary",
            metadata={"intent": "general", "intent_type": "general_query", "is_rag": False},
        )
        return {"intent": "general", "intent_type": "general_query"}

    llm = state["llm"]
    conversation_only = (
        isinstance(retrieval_options, dict)
        and str(retrieval_options.get("access_scope_mode") or "").lower()
        == "conversation_only"
    )

    dataset_hints: list[str] = []
    if not conversation_only:
        try:
            dataset_hints = list_dataset_intent_hints(state.get("user_role"))
        except Nl2SqlCatalogError as exc:
            logger.warning(
                "nl2sql_intent_hints_unavailable",
                error_type=type(exc).__name__,
            )
    user_message = _intent_user_message(question, dataset_hints)

    with telemetry.span(
        "rag_worker.node.analyze",
        metadata={
            "node": "analyze",
            "question_length": len(question),
            "nl2sql_dataset_hint_count": len(dataset_hints),
        },
    ):
        raw: str = llm.chat([
            {"role": "system", "content": prompts.intent_prompt},
            {"role": "user", "content": user_message},
        ], state.get("token_save", False))

    classified_intent = _parse_intent(raw)
    # Conversation attachments currently enter the document/RAG ingest path.
    # Even when an aggregate-looking question is classified as NL2SQL, routing
    # it to the dataset catalog would skip the attached document entirely.
    intent = "rag" if conversation_only else classified_intent
    intent_type = f"{intent}_query"

    logger.info(
        "analyze",
        question=question,
        intent=intent,
        classified_intent=classified_intent,
        conversation_only=conversation_only,
        raw_response=raw,
    )
    telemetry.event(
        "rag_worker.intent.summary",
        metadata={
            "intent": intent,
            "intent_type": intent_type,
            "classified_intent": classified_intent,
            "conversation_only": conversation_only,
        },
    )

    return {
        "intent": intent,
        "intent_type": intent_type,
    }
