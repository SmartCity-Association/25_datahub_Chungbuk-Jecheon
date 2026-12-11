"""Validate document access and conversation-link metadata."""

from __future__ import annotations

import uuid

ACCESS_SCOPES = frozenset({"open", "close"})


def normalize_access_scope(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(str(value).strip().split()).lower()
    if normalized not in ACCESS_SCOPES:
        raise ValueError(f"Unsupported access_scope: {value}")
    return normalized


def normalize_conversation_link(*, is_conversation: bool, conversation_id: str | None) -> tuple[bool, str | None]:
    if not isinstance(is_conversation, bool):
        raise ValueError("is_conversation must be a boolean")

    normalized_id = None
    if conversation_id is not None:
        raw_id = " ".join(str(conversation_id).strip().split())
        if raw_id:
            try:
                normalized_id = str(uuid.UUID(raw_id))
            except ValueError as exc:
                raise ValueError("conversation_id must be a UUID") from exc

    if is_conversation and normalized_id is None:
        raise ValueError("conversation_id is required when is_conversation is true")
    if not is_conversation and normalized_id is not None:
        raise ValueError("conversation_id must be null when is_conversation is false")
    return is_conversation, normalized_id
