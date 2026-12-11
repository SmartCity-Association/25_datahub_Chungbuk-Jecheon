"""Guard and regenerate graph nodes."""

from __future__ import annotations

from app.graphs.nodes.prompting import prompt_bundle_from_state
from app.graphs.parsing import _parse_judge_score
from app.graphs.state import RagState
from app.prompts.base import PromptBundle
from app.telemetry import telemetry


def hallucination_check(
    state: RagState, *, prompts: PromptBundle
) -> RagState:
    """LLM 기반 근거 검사 (Plan 016 D-4)."""
    from app.config import settings

    prompts = prompt_bundle_from_state(state, prompts)
    llm = state["llm"]
    hits = state.get("hits", [])
    answer = state.get("answer", "")
    original = state.get("original_question") or state.get("question", "")
    sources_text = "\n\n".join(
        f"[{i + 1}] {h.get('content', '')}" for i, h in enumerate(hits)
    )
    prompt_text = prompts.hallucination_judge_prompt.format(
        question=original,
        answer=answer,
        sources=sources_text,
    )
    with telemetry.span(
        "rag_worker.node.hallucination_check",
        metadata={
            "node": "hallucination_check",
            "source_count": len(hits),
            "answer_chars": min(len(answer), 50_000),
        },
        model=getattr(llm, "model", None),
    ):
        raw = llm.chat([{"role": "user", "content": prompt_text}], state.get("token_save", False))
    score = _parse_judge_score(raw)
    telemetry.event(
        "rag_worker.faithfulness.summary",
        metadata={
            "faithfulness_score": round(float(score), 4),
            "source_count": len(hits),
            "threshold": settings.hallucination_threshold,
            "passed": score >= settings.hallucination_threshold,
        },
    )
    return {
        "hallucination_score": score,
        "hallucination_ok": score >= settings.hallucination_threshold,
    }


def regenerate_hint(state: RagState) -> RagState:
    """재생성 경로를 활성화합니다."""
    count = state.get("regenerate_count", 0) + 1
    return {
        "regenerate_count": count,
        "regenerate_hint_active": True,
        "buffered_tokens": [],
    }
