"""Resolve tenant-scoped external prompt assets."""

from __future__ import annotations

from pathlib import Path

from common.prompt_files import prompt_directory, read_prompt_file

from app.prompts.contracts import (
    PromptKey,
    get_file_managed_prompt_keys,
    get_langfuse_managed_prompt_keys,
    prompt_field_name,
)


def prompt_file_path(tenant_id: str, key: PromptKey) -> Path:
    return prompt_directory() / tenant_id / f"{key.value}.md"


def langfuse_fallback_prompt_file_path(tenant_id: str, key: PromptKey) -> Path:
    return prompt_directory() / tenant_id / "langfuse-fallback" / f"{key.value}.md"


def load_file_managed_prompt_fields(tenant_id: str) -> dict[str, str]:
    return {
        prompt_field_name(key): read_prompt_file(prompt_file_path(tenant_id, key))
        for key in get_file_managed_prompt_keys(tenant_id)
    }


def load_langfuse_fallback_prompt_fields(tenant_id: str) -> dict[str, str]:
    return {
        prompt_field_name(key): read_prompt_file(langfuse_fallback_prompt_file_path(tenant_id, key))
        for key in get_langfuse_managed_prompt_keys(tenant_id)
    }
