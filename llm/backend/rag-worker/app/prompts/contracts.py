"""Langfuse 프롬프트 관리용 계약 정의.

이 파일은 "어떤 프롬프트 슬롯을 시스템이 알고 있어야 하는지"와
"각 슬롯이 ``PromptBundle``의 어떤 필드에 들어가는지"만 관리한다.
실제 프롬프트 본문은 로컬 tenant bundle 또는 Langfuse에서 가져온다.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

from app.prompts.base import PromptBundle


class PromptKey(StrEnum):
    """LangGraph 노드가 요구하는 프롬프트 역할 슬롯."""

    SYSTEM = "system"
    INTENT = "intent"
    REWRITE = "rewrite"
    HALLUCINATION_JUDGE = "hallucination_judge"
    REGENERATE_HINT = "regenerate_hint"
    FOLLOW_UP = "follow_up"
    TYPO_REWRITE = "typo_rewrite"
    RAG_FALLBACK = "rag_fallback"
    FALLBACK_SAFETY_JUDGE = "fallback_safety_judge"
    FALLBACK_REGENERATE_HINT = "fallback_regenerate_hint"
    GENERAL_SYSTEM = "general_system"
    NL2SQL_DATASET_MATCH = "nl2sql_dataset_match"
    NL2SQL_SQL_GENERATE = "nl2sql_sql_generate"
    NL2SQL_ANSWER = "nl2sql_answer"
    NL2SQL_FOLLOW_UP = "nl2sql_follow_up"


PROMPT_KEYS: Final[tuple[PromptKey, ...]] = tuple(PromptKey)

LANGFUSE_MANAGED_PROMPT_KEYS: Final[frozenset[PromptKey]] = frozenset(
    {
        PromptKey.SYSTEM,
        PromptKey.INTENT,
        PromptKey.FOLLOW_UP,
        PromptKey.RAG_FALLBACK,
        PromptKey.GENERAL_SYSTEM,
        PromptKey.NL2SQL_DATASET_MATCH,
        PromptKey.NL2SQL_SQL_GENERATE,
        PromptKey.NL2SQL_ANSWER,
        PromptKey.NL2SQL_FOLLOW_UP,
    }
)
FILE_MANAGED_PROMPT_KEYS: Final[frozenset[PromptKey]] = frozenset(
    set(PROMPT_KEYS) - LANGFUSE_MANAGED_PROMPT_KEYS
)

PROMPT_FIELD_BY_KEY: Final[dict[PromptKey, str]] = {
    PromptKey.SYSTEM: "system_prompt",
    PromptKey.INTENT: "intent_prompt",
    PromptKey.REWRITE: "rewrite_prompt",
    PromptKey.HALLUCINATION_JUDGE: "hallucination_judge_prompt",
    PromptKey.REGENERATE_HINT: "regenerate_hint_prompt",
    PromptKey.FOLLOW_UP: "follow_up_prompt",
    PromptKey.TYPO_REWRITE: "typo_rewrite_prompt",
    PromptKey.RAG_FALLBACK: "rag_fallback_prompt",
    PromptKey.FALLBACK_SAFETY_JUDGE: "fallback_safety_judge_prompt",
    PromptKey.FALLBACK_REGENERATE_HINT: "fallback_regenerate_hint_prompt",
    PromptKey.GENERAL_SYSTEM: "general_system_prompt",
    PromptKey.NL2SQL_DATASET_MATCH: "nl2sql_dataset_match_prompt",
    PromptKey.NL2SQL_SQL_GENERATE: "nl2sql_sql_generate_prompt",
    PromptKey.NL2SQL_ANSWER: "nl2sql_answer_prompt",
    PromptKey.NL2SQL_FOLLOW_UP: "nl2sql_follow_up_prompt",
}

ACTIVE_PROMPT_KEYS_BY_PROFILE: Final[dict[str, tuple[PromptKey, ...]]] = {
    "chungbuk-do": (
        PromptKey.SYSTEM,
        PromptKey.INTENT,
        PromptKey.REWRITE,
        PromptKey.HALLUCINATION_JUDGE,
        PromptKey.REGENERATE_HINT,
        PromptKey.FOLLOW_UP,
        PromptKey.RAG_FALLBACK,
        PromptKey.FALLBACK_SAFETY_JUDGE,
        PromptKey.FALLBACK_REGENERATE_HINT,
        PromptKey.GENERAL_SYSTEM,
        PromptKey.NL2SQL_DATASET_MATCH,
        PromptKey.NL2SQL_SQL_GENERATE,
        PromptKey.NL2SQL_ANSWER,
        PromptKey.NL2SQL_FOLLOW_UP,
    ),
    "jecheon-si": (
        PromptKey.SYSTEM,
        PromptKey.INTENT,
        PromptKey.REWRITE,
        PromptKey.HALLUCINATION_JUDGE,
        PromptKey.REGENERATE_HINT,
        PromptKey.FOLLOW_UP,
        PromptKey.RAG_FALLBACK,
        PromptKey.FALLBACK_SAFETY_JUDGE,
        PromptKey.FALLBACK_REGENERATE_HINT,
        PromptKey.GENERAL_SYSTEM,
        PromptKey.NL2SQL_DATASET_MATCH,
        PromptKey.NL2SQL_SQL_GENERATE,
        PromptKey.NL2SQL_ANSWER,
        PromptKey.NL2SQL_FOLLOW_UP,
    ),
}


def get_active_prompt_keys(profile_id: str) -> tuple[PromptKey, ...]:
    """Return prompt slots actively used by a tenant/profile graph."""
    return ACTIVE_PROMPT_KEYS_BY_PROFILE.get(profile_id, PROMPT_KEYS)


def get_langfuse_managed_prompt_keys(profile_id: str) -> tuple[PromptKey, ...]:
    """Return active prompt slots whose text is managed in Langfuse."""
    return tuple(
        key
        for key in get_active_prompt_keys(profile_id)
        if key in LANGFUSE_MANAGED_PROMPT_KEYS
    )


def get_file_managed_prompt_keys(profile_id: str) -> tuple[PromptKey, ...]:
    """Return active prompt slots whose text is managed in code files."""
    return tuple(
        key
        for key in get_active_prompt_keys(profile_id)
        if key in FILE_MANAGED_PROMPT_KEYS
    )


def is_langfuse_managed_prompt_key(key: PromptKey) -> bool:
    """Return whether ``key`` should be fetched from Langfuse."""
    return key in LANGFUSE_MANAGED_PROMPT_KEYS


def prompt_field_name(key: PromptKey) -> str:
    """Return the ``PromptBundle`` field that stores ``key``."""
    return PROMPT_FIELD_BY_KEY[key]


def prompt_text_from_bundle(bundle: PromptBundle, key: PromptKey) -> str:
    """Read one prompt text from a bundle."""
    return str(getattr(bundle, prompt_field_name(key)))


def langfuse_prompt_name(
    profile_id: str,
    key: PromptKey,
    *,
    prefix: str = "",
) -> str:
    """Build the Langfuse prompt name for a tenant/profile prompt slot."""
    base = f"{profile_id}.{key.value}"
    cleaned_prefix = prefix.strip().strip("/")
    if not cleaned_prefix:
        return base
    return f"{cleaned_prefix}.{base}"
