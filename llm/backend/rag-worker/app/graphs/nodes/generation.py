"""Prompt packing, answer generation, finalization, and history nodes."""

from __future__ import annotations

from common.privacy import redact_pii, redact_text

from app.graphs.nodes.prompting import prompt_bundle_from_state
from app.graphs.sources import _build_sources
from app.graphs.state import RagState
from app.prompts.base import PromptBundle
from app.telemetry import telemetry


def pack(state: RagState, *, prompts: PromptBundle) -> RagState:
    """테넌트의 PromptBundle를 사용하여 LLM 프롬프트 메시지를 조립합니다."""
    prompts = prompt_bundle_from_state(state, prompts)
    context = "\n\n".join(h.get("content", "") for h in state.get("hits", []))
    hint = (
        prompts.regenerate_hint_prompt
        if state.get("regenerate_hint_active")
        else ""
    )
    system_content = f"{hint}{prompts.system_prompt}\n\nContext:\n{context}"
    history = state.get("history") or []
    messages: list[dict] = [{"role": "system", "content": system_content}]
    messages.extend(history)
    messages.append({"role": "user", "content": state["question"]})
    return {"messages": messages}


def generate(state: RagState, *, buffered: bool = False) -> RagState:
    """LLM을 호출합니다. 스트리밍, 블로킹, 버퍼링 스트리밍 모드가 있습니다."""
    emit_phase = state.get("emit_phase")
    if emit_phase is not None:
        regen = state.get("regenerate_count", 0)
        payload: dict | None = {"retry": regen} if regen > 0 else None
        emit_phase("generation", payload)

    llm = state["llm"]
    messages = state["messages"]
    emit_token = state.get("emit_token")

    with telemetry.span(
        "rag_worker.node.generate",
        metadata={
            "node": "generate",
            "buffered": buffered,
            "message_count": len(messages),
        },
        model=getattr(llm, "model", None),
    ):
        if emit_token is None:
            answer = redact_text(llm.chat(messages, state.get("token_save", False)))
            telemetry.event(
                "rag_worker.generation.summary",
                metadata={
                    "answer_chars": min(len(answer), 500_000),
                    "buffered": buffered,
                },
            )
            return {"answer": answer, "buffered_tokens": []}

        tokens: list[str] = []
        for token in llm.stream_chat(messages, state.get("token_save", False)):
            tokens.append(token)
        raw_answer = "".join(tokens)
        answer = redact_text(raw_answer)
        # Tokens can split a phone/email across chunks. Redact the complete
        # answer before any SSE event or intermediate checkpoint is written.
        if answer != raw_answer:
            tokens = [answer]
        if not buffered:
            for token in tokens:
                emit_token(token)

    telemetry.event(
        "rag_worker.generation.summary",
        metadata={
            "answer_chars": min(len(answer), 500_000),
            "buffered": buffered,
        },
    )
    return {
        "answer": answer,
        "buffered_tokens": tokens if buffered else [],
    }


def finalize(state: RagState) -> RagState:
    """버퍼링된 토큰을 플러시하고, 소스를 프로젝트하고, 검증 이벤트를 발생시킵니다."""
    emit_token = state.get("emit_token")
    buffered = state.get("buffered_tokens") or []
    if emit_token is not None and buffered:
        for tok in buffered:
            emit_token(tok)

    answer = state.get("answer", "")
    sources = (
        []
        if (state.get("intent") or "").lower() in ("nl2sql", "general")
        else redact_pii(_build_sources(state.get("hits", []), answer))
    )
    emit = state.get("emit_phase")
    if emit is not None:
        emit("verification", None)
    return {
        "sources": sources,
        "follow_up_questions": [],
        "buffered_tokens": [],
    }


def persist_turn(state: RagState) -> RagState:
    """
        Plan 017 — 확정된 사용자/어시스턴트 대화를 ``history``에 추가.
        NL2SQL 요청은 멀티턴 대화 컨텍스트를 지원하지 않으므로
        질문과 답변을 ``history``에 추가하지 않습니다.
    """
    if (state.get("intent") or "").lower() == "nl2sql":
        return {}

    answer = state.get("answer") or ""
    if not answer:
        return {}
    
    user_text = redact_text(state.get("original_question") or state.get("question") or "")
    if not user_text:
        return {}
    
    return {
        "history": [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": redact_text(answer)},
        ],
    }
