"""Provider abstraction for embeddings and LLM generation.

The RAG pipeline uses OpenAI-compatible endpoints for both the public
OpenAI API and self-hosted vLLM servers.  Set ``OPENAI_*_BASE_URL`` to
point at vLLM; leave it empty to hit ``api.openai.com``.

Typical usage::

    from app.providers import get_embedder, get_llm

    embedder = get_embedder()
    vec = embedder.embed("hello world")

    llm = get_llm()
    for tok in llm.stream_chat([{"role": "user", "content": "hi"}]):
        ...
"""

from __future__ import annotations

from app.config import settings
from app.providers.base import EmbeddingProvider, LLMProvider
from app.providers.fastembed_bm25 import FastEmbedBM25
from app.providers.local_reranker import LocalHttpReranker
from app.providers.noop_reranker import NoOpReranker
from app.providers.openai_provider import OpenAIChat, OpenAIEmbedder
from app.providers.openai_reranker import OpenAILLMReranker
from app.providers.reranker_base import RerankCandidate, RerankProvider
from app.providers.sguard_provider import SGuardJailbreakGuard
from app.providers.sparse_base import SparseEmbedder


def _require_api_key() -> str:
    """Return the API key, using a dummy value when a custom base_url is set.

    vLLM ignores the key, so we only enforce a real key when hitting
    the public OpenAI API (i.e. no base_url override).
    """
    key = settings.openai_api_key
    if key:
        return key
    has_custom_base = settings.openai_llm_base_url or settings.openai_embed_base_url
    if has_custom_base:
        return "no-key"
    raise ValueError(
        "OPENAI_API_KEY is required when using the public OpenAI API. "
        "Set OPENAI_*_BASE_URL for self-hosted vLLM."
    )


def get_embedder() -> EmbeddingProvider:
    """Return an :class:`EmbeddingProvider` backed by the OpenAI-compatible API."""
    return OpenAIEmbedder(
        api_key=_require_api_key(),
        model=settings.openai_embed_model,
        timeout=settings.http_timeout,
        base_url=settings.openai_embed_base_url or None,
    )


def get_llm() -> LLMProvider:
    """Return an :class:`LLMProvider` backed by the OpenAI-compatible API."""
    return OpenAIChat(
        api_key=_require_api_key(),
        model=settings.openai_chat_model,
        timeout=settings.http_timeout,
        base_url=settings.openai_llm_base_url or None,
        temperature=settings.openai_chat_temperature,
    )


def get_reranker() -> RerankProvider:
    """Return a :class:`RerankProvider` matching ``settings.rerank_provider``.

    Provider selection (Plan 016 D-3):

    * ``local`` — :class:`LocalHttpReranker` pointed at the vLLM
      ``/rerank`` endpoint started by ``engines/reranker-engine.sh``.
      This is the production path; the cross-encoder cost is paid on
      GPU, not in the worker process.
    * ``openai`` — :class:`OpenAILLMReranker`, an LLM-as-judge
      fallback that reuses the project's chat LLM. Good for
      OpenAI-only dev environments where the local engine is
      unavailable.
    * ``noop`` — :class:`NoOpReranker`, a passthrough that preserves
      retrieval order. Used by tests and as the operational rollback
      (``RERANK_PROVIDER=noop``) that reduces Plan 016 to Plan 015
      behaviour without code changes.
    """
    provider = settings.rerank_provider.lower()
    if provider == "local":
        return LocalHttpReranker(
            base_url=settings.reranker_url,
            model=settings.reranker_model,
            timeout=settings.http_timeout,
        )
    if provider == "openai":
        # OpenAILLMReranker needs the same chat LLM the DAG's generate
        # node uses. Resolving lazily keeps the factory cheap when the
        # openai path is never actually selected.
        return OpenAILLMReranker(llm=get_llm())
    if provider == "noop":
        return NoOpReranker()
    raise ValueError(f"Unknown rerank_provider={settings.rerank_provider!r}")


def get_input_guard() -> SGuardJailbreakGuard | None:
    """Return the SGuard input guard, or ``None`` when disabled.

    The guard screens user queries for prompt injection and malicious /
    attack syntax via the SGuard JailbreakFilter served on vLLM. When
    ``settings.sguard_enabled`` is False (the default) this returns
    ``None`` so the ``input_guard`` graph node passes the query straight
    through — keeping the feature behind an opt-in flag for gradual
    rollout. The ``input_guard`` node is the sole consumer; it is
    resolved here (rather than inside the node) so tests can monkey-patch
    ``app.tasks.query.get_input_guard`` and see the fake flow through the
    initial state, mirroring the other ``get_*`` factories.
    """
    if not settings.sguard_enabled:
        return None
    return SGuardJailbreakGuard(
        base_url=settings.sguard_base_url,
        model=settings.sguard_model,
        timeout=settings.sguard_timeout,
        unsafe_threshold=settings.sguard_unsafe_threshold,
        fail_open=settings.sguard_fail_open,
    )


def get_sparse_embedder() -> SparseEmbedder:
    """Return a :class:`SparseEmbedder` matching ``settings.sparse_provider``.

    Plan 014 only wires ``bm25`` (fastembed's ``Qdrant/bm25``), but the
    factory surface is kept so that future encoders (SPLADE, Korean
    morphological BM25, ...) can be added as new arms without touching
    callers. Unknown provider names raise at call-time so the error
    surfaces at the first ``rag.query`` invocation rather than silently
    falling back to dense-only.
    """
    provider = settings.sparse_provider.lower()
    if provider == "bm25":
        return FastEmbedBM25(model_name=settings.sparse_model)
    raise ValueError(f"Unknown sparse_provider={settings.sparse_provider!r}")


__all__ = [
    "EmbeddingProvider",
    "FastEmbedBM25",
    "LLMProvider",
    "LocalHttpReranker",
    "NoOpReranker",
    "OpenAIChat",
    "OpenAIEmbedder",
    "OpenAILLMReranker",
    "RerankCandidate",
    "RerankProvider",
    "SGuardJailbreakGuard",
    "SparseEmbedder",
    "get_embedder",
    "get_input_guard",
    "get_llm",
    "get_reranker",
    "get_sparse_embedder",
]
