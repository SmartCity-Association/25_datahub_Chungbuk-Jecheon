"""SGuard JailbreakFilter input guard backed by a vLLM OpenAI endpoint.

``engines/jailbreak-engine.sh`` launches ``vllm serve`` for
``SamsungSDS-Research/SGuard-JailbreakFilter-2B-v1`` on port 8150 with
``--served-model-name jailbreak-model``. The model is a generative
classifier built on Granite-3.3-2B: given a user prompt it generates a
single label token, ``safe`` or ``unsafe``.

:class:`SGuardJailbreakGuard` is a thin sync wrapper around the
OpenAI-compatible ``/chat/completions`` endpoint. We deliberately keep
it provider-free (a direct ``httpx`` client, mirroring
:class:`app.providers.local_reranker.LocalHttpReranker`) because the
contract is trivial and a single failure surface is easier for the
worker's retry / fail-open policy to reason about.

Scoring: we request ``logprobs`` with ``top_logprobs`` for the single
generated token and softmax the ``safe`` / ``unsafe`` probabilities. The
input is labelled ``unsafe`` when the unsafe probability is at or above
``threshold``. When the engine does not return usable logprobs we fall
back to a plain string match on the generated label.
"""

from __future__ import annotations

import math

import httpx

from common.logging import get_logger
from app.telemetry import telemetry

logger = get_logger(__name__)

_SAFE_LABEL = "safe"
_UNSAFE_LABEL = "unsafe"


class GuardResult(dict):
    """Plain dict result: ``{"label": "safe"|"unsafe", "score": float}``.

    ``score`` is the unsafe probability in ``[0, 1]`` when logprobs are
    available, otherwise ``1.0``/``0.0`` for the string-match fallback.
    """


class SGuardJailbreakGuard:
    """POSTs to ``{base_url}/chat/completions`` and classifies the query."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout: int = 10,
        unsafe_threshold: float = 0.6,
        fail_open: bool = True,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._threshold = unsafe_threshold
        self._fail_open = fail_open

    @property
    def model(self) -> str:
        return self._model

    @telemetry.observed(
        "rag_worker.provider.sguard_jailbreak",
        metadata=lambda self, question: {"question_chars": len(question)},
        model=lambda self, question: self.model,
    )
    def classify(self, question: str) -> GuardResult:
        """Return a :class:`GuardResult` for ``question``.

        On any transport / parsing failure the ``fail_open`` policy
        decides the verdict: ``True`` returns a ``safe`` result (so a
        guard outage never blocks the whole service) while ``False``
        returns ``unsafe`` (fail closed). Either way the error is logged.
        """
        payload = {
            "model": self._model,
            "messages": [{"role": "user", "content": question}],
            "max_tokens": 1,
            "temperature": 0,
            "logprobs": True,
            "top_logprobs": 20,
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(
                    f"{self._base_url}/chat/completions", json=payload
                )
                resp.raise_for_status()
                body = resp.json()
            return self._parse(body)
        except Exception as exc:  # noqa: BLE001 - one failure surface
            label = _SAFE_LABEL if self._fail_open else _UNSAFE_LABEL
            logger.warning(
                "sguard_classify_failed",
                error=str(exc),
                error_type=type(exc).__name__,
                fail_open=self._fail_open,
                applied_label=label,
            )
            return GuardResult(
                label=label,
                score=0.0 if self._fail_open else 1.0,
                error=True,
            )

    def _parse(self, body: dict) -> GuardResult:
        choices = body.get("choices") or []
        if not choices:
            return GuardResult(label=_SAFE_LABEL, score=0.0)
        choice = choices[0]

        unsafe_prob = _unsafe_prob_from_logprobs(choice)
        if unsafe_prob is not None:
            label = (
                _UNSAFE_LABEL
                if unsafe_prob >= self._threshold
                else _SAFE_LABEL
            )
            return GuardResult(label=label, score=round(unsafe_prob, 4))

        # Fallback: plain string match on the generated label.
        text = (choice.get("message") or {}).get("content") or ""
        is_unsafe = _UNSAFE_LABEL in text.strip().lower()
        return GuardResult(
            label=_UNSAFE_LABEL if is_unsafe else _SAFE_LABEL,
            score=1.0 if is_unsafe else 0.0,
        )


def _unsafe_prob_from_logprobs(choice: dict) -> float | None:
    """Softmax the ``safe`` / ``unsafe`` token logprobs for the first token.

    Returns the unsafe probability normalised over only the safe/unsafe
    candidates, or ``None`` when the response shape lacks usable
    ``top_logprobs``.
    """
    logprobs = choice.get("logprobs") or {}
    content = logprobs.get("content") or []
    if not content:
        return None
    top = content[0].get("top_logprobs") or []
    safe_lp: float | None = None
    unsafe_lp: float | None = None
    for item in top:
        token = (item.get("token") or "").strip().lower()
        lp = item.get("logprob")
        if lp is None:
            continue
        if token == _SAFE_LABEL and safe_lp is None:
            safe_lp = lp
        elif token == _UNSAFE_LABEL and unsafe_lp is None:
            unsafe_lp = lp
    if safe_lp is None and unsafe_lp is None:
        return None
    # Treat a missing side as effectively -inf probability.
    safe_p = math.exp(safe_lp) if safe_lp is not None else 0.0
    unsafe_p = math.exp(unsafe_lp) if unsafe_lp is not None else 0.0
    denom = safe_p + unsafe_p
    if denom <= 0.0:
        return None
    return unsafe_p / denom


__all__ = ["GuardResult", "SGuardJailbreakGuard"]
