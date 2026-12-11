"""Safety graph nodes: input guard, block, and output PII masking.

Three nodes wire the project's safety policy into every tenant graph:

* :func:`input_guard` — runs first (right after ``START``). It asks the
  injected SGuard JailbreakFilter whether the user query is a prompt
  injection / malicious-or-attack prompt and records the verdict in
  ``input_safe``. When the guard is disabled (``state["input_guard"]``
  is ``None``) it passes through as safe.
* :func:`guard_block` — the short-circuit terminal for unsafe input. It
  returns the tenant's fixed guidance message *instead of* calling the
  main LLM, emitting it over the stream when streaming. Input PII is
  already redacted at the API/worker boundary before reaching this node.
* :func:`output_guard` — runs just before ``persist_turn`` on the happy
  path. It masks PII / sensitive spans in the drafted answer (and the
  buffered streaming tokens) with the rule-based
  :func:`app.guards.pii.mask_pii`.
"""

from __future__ import annotations

from common.logging import get_logger

from app.graphs.nodes.prompting import prompt_bundle_from_state
from app.graphs.state import RagState
from app.guards.pii import mask_pii
from app.prompts.base import PromptBundle
from app.telemetry import telemetry

logger = get_logger(__name__)


def input_guard(state: RagState) -> RagState:
    """SGuard 기반 입력 가드 — 인젝션/악성·공격 구문 탐지."""
    guard = state.get("input_guard")
    if guard is None:
        # 가드 비활성화(SGUARD_ENABLED=false) → 통과(추가 phase 미발생).
        return {
            "input_safe": True,
            "input_guard_label": "safe",
            "input_guard_score": 0.0,
        }

    emit = state.get("emit_phase")
    if emit is not None:
        emit("safety", None)

    question = state.get("question", "")
    with telemetry.span(
        "rag_worker.node.input_guard",
        metadata={"node": "input_guard", "question_length": len(question)},
        model=getattr(guard, "model", None),
    ):
        result = guard.classify(question)

    label = result.get("label", "safe")
    score = float(result.get("score", 0.0))
    is_safe = label != "unsafe"
    logger.info(
        "input_guard",
        label=label,
        score=round(score, 4),
        safe=is_safe,
    )
    telemetry.event(
        "rag_worker.input_guard.summary",
        metadata={"label": label, "score": round(score, 4), "safe": is_safe},
    )
    return {
        "input_safe": is_safe,
        "input_guard_label": label,
        "input_guard_score": score,
    }


def guard_block(state: RagState, *, prompts: PromptBundle) -> RagState:
    """차단된 입력에 대한 고정 안내 메시지를 반환(메인 LLM 미호출)."""
    prompts = prompt_bundle_from_state(state, prompts)
    message = prompts.blocked_message

    emit_token = state.get("emit_token")
    if emit_token is not None:
        emit_token(message)

    telemetry.event(
        "rag_worker.input_guard.blocked",
        metadata={"label": state.get("input_guard_label", "unsafe")},
    )
    return {
        "answer": message,
        "sources": [],
        "follow_up_questions": [],
        "buffered_tokens": [],
        "is_blocked": True,
    }


def output_guard(state: RagState) -> RagState:
    """규칙/정규식 기반으로 답변의 PII/민감정보를 마스킹."""
    from app.config import settings

    if not settings.pii_filter_enabled:
        return {}

    answer = state.get("answer") or ""
    if not answer:
        return {}

    masked, findings = mask_pii(answer)
    if not findings:
        return {}

    logger.info(
        "output_guard_masked",
        finding_count=len(findings),
        categories=sorted({f.category for f in findings}),
    )
    telemetry.event(
        "rag_worker.output_guard.summary",
        metadata={
            "masked": True,
            "finding_count": len(findings),
            "categories": sorted({f.category for f in findings}),
        },
    )
    update: RagState = {"answer": masked}
    # 스트리밍 경로는 finalize가 buffered_tokens를 플러시하므로
    # 마스킹된 답변을 단일 청크로 치환한다.
    if state.get("buffered_tokens"):
        update["buffered_tokens"] = [masked]
    return update
