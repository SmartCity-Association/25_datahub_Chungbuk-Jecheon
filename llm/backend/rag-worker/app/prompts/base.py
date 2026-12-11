"""Tenant-scoped prompt bundle contracts and profile registry."""

from __future__ import annotations

from dataclasses import dataclass, replace

#: Safety: 입력 가드(SGuard)가 사용자 질의를 인젝션/악성·공격 구문으로
#: 판정했을 때 메인 LLM 대신 반환하는 고정 안내 메시지. 테넌트별로
#: 어조를 맞추고 싶으면 PromptBundle에서 override 한다.
DEFAULT_BLOCKED_MESSAGE = (
    "죄송합니다. 요청하신 내용은 보안 정책상 처리할 수 없습니다. "
)

@dataclass(frozen=True)
class PromptBundle:
    """Immutable bundle of tenant-specific prompt inputs."""

    domain_name: str
    citation_style: str = "default"
    system_prompt: str = ""
    intent_prompt: str = ""
    follow_up_prompt: str = ""
    rag_fallback_prompt: str = ""
    rewrite_prompt: str = ""
    hallucination_judge_prompt: str = ""
    regenerate_hint_prompt: str = ""
    typo_rewrite_prompt: str = ""
    fallback_safety_judge_prompt: str = ""
    fallback_regenerate_hint_prompt: str = ""
    general_system_prompt: str = ""
    nl2sql_dataset_match_prompt: str = ""
    nl2sql_sql_generate_prompt: str = ""
    nl2sql_answer_prompt: str = ""
    nl2sql_follow_up_prompt: str = ""

    # Safety: fixed guidance message returned by ``guard_block`` when the
    # SGuard input guard flags the query. Defaulted so existing tenant
    # bundles need no change.
    blocked_message: str = DEFAULT_BLOCKED_MESSAGE

#: Tenant id → PromptBundle. Populated by ``register_prompts`` at
#: module-import time from ``app.prompts.<tenant>`` files. Kept as a
#: plain dict so tests can snapshot / restore it without touching a
#: custom API.
PROMPTS: dict[str, PromptBundle] = {}


def register_prompts(tenant_id: str, bundle: PromptBundle) -> None:
    """Register ``bundle`` under ``tenant_id`` (overwrites on conflict).

    Overwrite-on-conflict is the right default because the intended
    callers are test fixtures and per-module import-side effects —
    both benefit from idempotency. Production always seeds the
    registry exactly once per tenant via the eager imports in
    :mod:`app.prompts.__init__`.
    """
    PROMPTS[tenant_id] = bundle


def get_prompt_profile(tenant_id: str) -> PromptBundle:
    """Return the :class:`PromptBundle` registered for ``tenant_id``.

    Raises :class:`ValueError` with the sorted list of known tenants
    so the failure message doubles as the deployment checklist.
    """
    if tenant_id not in PROMPTS:
        known = sorted(PROMPTS) or ["(none registered)"]
        raise ValueError(
            f"No prompt bundle registered for tenant_id={tenant_id!r}; "
            f"known tenants: {known}"
        )
    return PROMPTS[tenant_id]


def get_prompts(tenant_id: str) -> PromptBundle:
    """Load the complete external file bundle for a registered tenant."""
    from app.prompts.file_loader import load_file_managed_prompt_fields, load_langfuse_fallback_prompt_fields

    return replace(
        get_prompt_profile(tenant_id),
        **load_file_managed_prompt_fields(tenant_id),
        **load_langfuse_fallback_prompt_fields(tenant_id),
    )


def list_tenants() -> list[str]:
    """Snapshot of the currently registered tenant ids (sorted)."""
    return sorted(PROMPTS)
