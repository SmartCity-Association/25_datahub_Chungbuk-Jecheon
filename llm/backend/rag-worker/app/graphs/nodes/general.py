"""General-intent graph nodes (no retrieval)."""

from __future__ import annotations

from app.graphs.nodes.prompting import prompt_bundle_from_state
from app.graphs.state import RagState
from app.prompts.base import PromptBundle


def general_pack(state: RagState, *, prompts: PromptBundle) -> RagState:
    """Assemble a general-conversation prompt without retrieved context."""
    prompts = prompt_bundle_from_state(state, prompts)
    history = state.get("history") or []
    messages: list[dict] = [
        {"role": "system", "content": prompts.general_system_prompt}
    ]
    messages.extend(history)
    messages.append({"role": "user", "content": state["question"]})
    return {
        "messages": messages,
        "hits": [],
        "reranked_hits": [],
        "sources": [],
        "is_fallback": False,
    }
