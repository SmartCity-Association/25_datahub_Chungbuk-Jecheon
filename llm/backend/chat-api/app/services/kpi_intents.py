"""KPI intent helpers for chat dispatch.

chat-api is the boundary that knows user-facing actions. rag-worker only
receives explicit KPI hints and validates them before echoing completion
metadata back. Keep this module deterministic; broad keyword inference belongs
in a future classifier, not in request plumbing.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from common.kpi_events import infer_kpi_event_type

_ACTION_KEY_TO_KPI_INTENT = {
    "settlement-info": "settlement_info",
    "settlement-info-answer": "settlement_info",
    "settlement-recommendation-explanation": "settlement_recommendation_explanation",
    "tourism-info": "tourism_info",
    "tourism-info-answer": "tourism_info",
    "tourism-recommendation": "tourism_recommendation",
}

_ACTION_PREFIX_TO_KPI_INTENT = {
    "settlement-info:": "settlement_info",
    "settlement-info-": "settlement_info",
    "settlement-recommendation-explanation:": "settlement_recommendation_explanation",
    "settlement-recommendation-explanation-": "settlement_recommendation_explanation",
    "tourism-info:": "tourism_info",
    "tourism-info-": "tourism_info",
    "tourism-recommendation:": "tourism_recommendation",
    "tourism-recommendation-": "tourism_recommendation",
}


def resolve_kpi_intent_from_action(
    selected_action: Mapping[str, Any] | None,
) -> str | None:
    """Return a KPI intent for an explicit rich-response action key."""
    if not selected_action:
        return None

    action_key = selected_action.get("key")
    if not isinstance(action_key, str):
        return None

    normalized_key = action_key.strip().lower()
    if not normalized_key:
        return None

    direct_intent = _ACTION_KEY_TO_KPI_INTENT.get(normalized_key)
    if direct_intent is not None:
        return direct_intent

    for prefix, intent in _ACTION_PREFIX_TO_KPI_INTENT.items():
        if normalized_key.startswith(prefix):
            return intent
    return None


def with_kpi_intent(
    retrieval_options: Mapping[str, Any] | None,
    *,
    selected_action: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """Merge a resolved KPI intent into worker retrieval options.

    Existing explicit KPI options win so internal callers can override action
    mapping without this helper rewriting their choice.
    """
    kpi_intent = resolve_kpi_intent_from_action(selected_action)
    if kpi_intent is None:
        return dict(retrieval_options) if retrieval_options is not None else None

    merged = dict(retrieval_options or {})
    if "kpi_event_type" in merged or "kpi_intent" in merged:
        return merged

    if infer_kpi_event_type({"intent": kpi_intent}) is None:
        return merged or None

    merged["kpi_intent"] = kpi_intent
    return merged
