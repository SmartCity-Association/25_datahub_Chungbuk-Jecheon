"""Output-side safety guards (rule/regex based).

Currently exposes :func:`app.guards.pii.mask_pii`, the rule-based
masker the ``output_guard`` graph node uses to redact personal /
sensitive information from LLM answers before they are flushed to the
SSE stream and persisted.
"""

from app.guards.pii import PiiFinding, mask_pii

__all__ = ["PiiFinding", "mask_pii"]
