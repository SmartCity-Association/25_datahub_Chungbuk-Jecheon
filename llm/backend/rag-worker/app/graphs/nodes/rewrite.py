"""Query rewrite graph node."""

from __future__ import annotations

from app.graphs.nodes.prompting import prompt_bundle_from_state
from app.graphs.state import RagState
from app.prompts.base import PromptBundle
from app.telemetry import telemetry


def query_rewrite(state: RagState, *, prompts: PromptBundle) -> RagState:
    """LLM 기반 질문 재작성 (Plan 016 D-3)."""
    prompts = prompt_bundle_from_state(state, prompts)
    llm = state["llm"]
    original = state.get("original_question") or state["question"]
    prompt_text = prompts.rewrite_prompt.format(question=original)
    with telemetry.span(
        "rag_worker.node.query_rewrite",
        metadata={
            "node": "query_rewrite",
            "rewrite_count": state.get("rewrite_count", 0),
            "original_len": min(len(original), 5_000),
        },
        model=getattr(llm, "model", None),
    ):
        raw = llm.chat([{"role": "user", "content": prompt_text}], state.get("token_save", False))
    new_question = raw.strip().strip('"').strip("'").strip()
    if not new_question:
        new_question = original
    count = state.get("rewrite_count", 0) + 1
    telemetry.event(
        "rag_worker.rewrite.summary",
        metadata={
            "new_question_len": len(new_question),
            "rewritten_query": new_question[:500],
            "changed": new_question != original,
        },
    )
    return {
        "question": new_question,
        "rewrite_count": count,
    }
