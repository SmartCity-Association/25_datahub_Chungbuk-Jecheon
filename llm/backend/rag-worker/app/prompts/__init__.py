"""Tenant prompt registry (Plan 015).

Importing this package eagerly imports each tenant module, which in
turn calls :func:`register_prompts` as a side effect. As a result
``from app.prompts import get_prompts`` is the only call a consumer
ever needs — the registry is fully populated by the time the import
returns.

Adding a new tenant is a two-file change::

    # app/prompts/ulsan_si.py
    from app.prompts.base import PromptBundle, register_prompts
    register_prompts("ulsan-si", PromptBundle(...))

    # this file
    from app.prompts import ulsan_si  # noqa: F401
"""

from __future__ import annotations

# Eager-load every tenant module so the registry is populated before
# any caller asks for a bundle. Each import runs ``register_prompts``
# as a side effect.
from app.prompts import chungbuk_do as _chungbuk_do  # noqa: F401
from app.prompts import jecheon_si as _jecheon_si  # noqa: F401

from app.prompts.base import (
    PROMPTS,
    PromptBundle,
    get_prompts,
    list_tenants,
    register_prompts,
)
from app.prompts.contracts import (
    FILE_MANAGED_PROMPT_KEYS,
    LANGFUSE_MANAGED_PROMPT_KEYS,
    PROMPT_KEYS,
    PromptKey,
    get_active_prompt_keys,
    get_file_managed_prompt_keys,
    get_langfuse_managed_prompt_keys,
    is_langfuse_managed_prompt_key,
    langfuse_prompt_name,
    prompt_field_name,
    prompt_text_from_bundle,
)
from app.prompts.file_loader import (
    langfuse_fallback_prompt_file_path,
    load_file_managed_prompt_fields,
    load_langfuse_fallback_prompt_fields,
    prompt_file_path,
)
from app.prompts.provider import (
    LangfusePromptProvider,
    LoadedPrompt,
    LoadedPromptBundle,
    LocalPromptProvider,
    PromptProvider,
)

__all__ = [
    "PROMPTS",
    "FILE_MANAGED_PROMPT_KEYS",
    "LANGFUSE_MANAGED_PROMPT_KEYS",
    "PROMPT_KEYS",
    "LangfusePromptProvider",
    "LoadedPrompt",
    "LoadedPromptBundle",
    "LocalPromptProvider",
    "PromptKey",
    "PromptBundle",
    "PromptProvider",
    "get_active_prompt_keys",
    "get_file_managed_prompt_keys",
    "get_langfuse_managed_prompt_keys",
    "get_prompts",
    "is_langfuse_managed_prompt_key",
    "langfuse_prompt_name",
    "langfuse_fallback_prompt_file_path",
    "load_file_managed_prompt_fields",
    "load_langfuse_fallback_prompt_fields",
    "list_tenants",
    "prompt_file_path",
    "prompt_field_name",
    "prompt_text_from_bundle",
    "register_prompts",
]
