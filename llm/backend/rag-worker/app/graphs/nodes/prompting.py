"""Resolve the supplied runtime bundle or the tenant's external files."""

from __future__ import annotations

from app.graphs.state import RagState
from app.prompts.base import PROMPTS, PromptBundle, get_prompts
from app.prompts.contracts import get_active_prompt_keys, prompt_text_from_bundle
from app.prompts.provider import LoadedPromptBundle


def prompt_bundle_from_state(
    state: RagState,
    fallback: PromptBundle,
) -> PromptBundle:
    bundle = state.get("prompts") or fallback
    if isinstance(bundle, LoadedPromptBundle):
        return bundle
    for tenant_id, profile in PROMPTS.items():
        if bundle is profile:
            return get_prompts(tenant_id)
    if not isinstance(bundle, PromptBundle):
        raise ValueError("An external prompt bundle is required")
    for key in get_active_prompt_keys(state.get("tenant_id") or "chungbuk-do"):
        if not prompt_text_from_bundle(bundle, key).strip():
            raise ValueError(f"Missing external prompt: {key.value}")
    return bundle
