"""LangGraph state schema (Plan 015).

``RagState`` is the single source of truth for what flows between
nodes. Every field is ``total=False`` so nodes only need to declare
the keys they actually produce — LangGraph merges partial returns
back into the running state.

Three groups of fields are worth calling out:

* **Injected providers** (``embedder``, ``retriever``, ``llm``,
  ``sparse_embedder_factory``, ``prompts``) are populated by the
  Celery task *before* ``graph.invoke`` and read by nodes as plain
  attribute lookups. Keeping the factories / instances in state —
  rather than closing over module-level functions inside the nodes —
  preserves the existing monkey-patch seam in
  ``backend/rag-worker/tests/test_query_tasks.py`` (tests patch
  ``query_mod.get_embedder`` etc. and the task layer forwards the
  patched instances into state).

* **Streaming hooks** (``emit_phase``, ``emit_token``,
  ``stream_key``) are ``None`` in sync mode. Nodes must null-check
  before calling; this is how the same graph powers both
  ``rag.query`` and ``rag.query_stream``.

* **Computed outputs** (``dense_vector``, ``hits``, ``messages``,
  ``answer``, ``sources``, ``follow_up_questions``, ``metadata``)
  are filled in by the corresponding nodes and read by the Celery
  task after invoke returns.
"""

from __future__ import annotations

import operator
from collections.abc import Callable
from typing import Annotated, Any, TypedDict

from langgraph.channels import UntrackedValue

#: Hook signature for step-progress events. First arg is a short
#: phase name (``analysis | retrieval | generation | verification``);
#: second is an optional JSON-serialisable payload that Plan 016+
#: may populate (e.g. ``{"hit_count": 7}``). Plan 015 leaves the
#: payload ``None`` at every emit site.
PhaseEmitter = Callable[[str, dict | None], None]

#: Hook signature invoked by :func:`app.graphs.base_nodes.generate`
#: once per LLM token. The Celery stream task wires this to an XADD
#: of ``type=token``. ``None`` disables streaming and switches the
#: LLM call to the non-streaming ``chat`` method so the sync task
#: sees the same ``chat_calls`` assertions it always has.
TokenEmitter = Callable[[str], None]


class RagState(TypedDict, total=False):
    # ── Input (populated by the Celery task) ─────────
    question: str
    #: Plan 016 — preserved verbatim across the ``query_rewrite``
    #: branch. ``question`` is the *current* search query (which may
    #: have been rewritten), ``original_question`` is always the text
    #: the user's input after PII redaction. The ``hallucination_judge`` prompt
    #: uses this instead of ``question`` so the judgement is against
    #: the user's real intent, not the rewrite.
    original_question: str
    session_id: str | None
    tenant_id: str
    top_k: int
    filters: dict | None
    retrieval_options: dict | None
    #: Verified server-owned caller role used by the NL2SQL catalog boundary.
    user_role: str | None
    intent_type: str
    token_save: bool | None

    # ── Injected providers (see module docstring) ────
    embedder: Any
    retriever: Any
    llm: Any
    #: Safety: SGuard JailbreakFilter input guard. ``None`` when
    #: ``settings.sguard_enabled`` is False — the ``input_guard`` node
    #: then passes the query straight through. Injected by the Celery
    #: task (``get_input_guard()``) like the other providers so tests can
    #: monkey-patch the factory.
    input_guard: Any
    #: Plan 016. Agentic graphs read this in the ``rerank`` node. It is
    #: injected by the task layer so tests can monkey-patch the factory.
    reranker: Any
    sparse_embedder_factory: Callable[[], Any] | None
    prompts: Any  # app.prompts.base.PromptBundle — kept ``Any`` to
                  # avoid a circular import; runtime type stays stable.

    # ── Streaming hooks (None in sync mode) ───────────
    stream_key: str | None
    emit_phase: PhaseEmitter | None
    emit_token: TokenEmitter | None

    # ── Safety guard bookkeeping ──────────────────────
    #: Set by ``input_guard``. ``False`` short-circuits the graph into
    #: ``guard_block`` (no main-LLM call). Defaults to ``True`` (allow)
    #: when the guard is disabled or fails open.
    input_safe: bool
    #: SGuard verdict label (``"safe"`` | ``"unsafe"``) for telemetry.
    input_guard_label: str
    #: SGuard unsafe probability in [0, 1] for telemetry / thresholds.
    input_guard_score: float
    #: Set by ``guard_block`` when an unsafe input was short-circuited
    #: with the fixed guidance message instead of a generated answer.
    is_blocked: bool

    # ── Intermediate (node outputs) ──────────────────
    dense_vector: list[float]
    hits: list[dict]
    #: Raw post-rerank snapshot for diagnostics. ``relevance_check``
    #: filters it into ``hits``, which ``pack`` / ``finalize`` consume.
    reranked_hits: list[dict]
    #: Prompt messages can contain raw SQL result values, so they must not be
    #: written to Redis checkpoints.
    messages: Annotated[list[dict], UntrackedValue(list[dict])]

    # ── CSV-backed NL2SQL path ─────────────────────────
    dataset_candidates: list[dict]
    matched_dataset: dict | None
    matched_datasets: list[dict]
    join_policy: dict | None
    generated_sql: str
    sql_explanation: str
    validated_sql: str
    sql_result_data: Annotated[list[dict], UntrackedValue(list[dict])]
    sql_row_count: int
    sql_execution_time_ms: int
    nl2sql_status: str
    #: Fixed diagnostic code distinguishing genuine absence from processing errors.
    nl2sql_reason: str
    #: True after an unmatched, unanswerable, or empty NL2SQL lookup switches to RAG.
    #: Keep nl2sql_status and selected dataset metadata for diagnostics.
    nl2sql_rag_fallback: bool
    # Observational numeric comparison only; no answer correction or blocking.
    numeric_fidelity_verified: bool
    numeric_fidelity_corrected: bool
    numeric_fidelity_method: str

    # ── RAG-API port: fallback flag ───────────────────
    #: Set to ``True`` by :func:`app.graphs.base_nodes.rag_fallback_node`
    #: when retrieval is empty or no hits pass relevance after retries.
    #: The conditional edge after
    #: ``generate`` reads this flag: fallback answers route into a
    #: fallback-specific safety judge instead of the source-grounding
    #: hallucination check.
    is_fallback: bool

    # ── Plan 016 conditional-edge bookkeeping ─────────
    #: Incremented by ``query_rewrite``; the relevance guard uses
    #: ``>= rewrite_max`` to force-exit the rewrite loop. Starts at
    #: 0 (set by the Celery task).
    rewrite_count: int
    #: Incremented by ``regenerate_hint``; the hallucination guard
    #: uses ``>= regenerate_max`` to force-exit the regenerate loop.
    regenerate_count: int
    #: Snapshot of the relevance_check result — used by the edge
    #: function that runs immediately after ``rerank``.
    relevance_ok: bool
    #: 0~1 score emitted by the LLM-as-judge; populated by
    #: ``hallucination_check`` and read by its conditional edge.
    hallucination_score: float
    #: Whether the judge's score met the threshold.
    hallucination_ok: bool
    #: 0~1 score emitted by the fallback safety judge; populated by
    #: ``fallback_safety_check`` for no-hit answers.
    fallback_safety_score: float
    #: Whether the fallback answer was transparent and conservative
    #: enough to send to the user.
    fallback_safety_ok: bool
    #: Flipped to ``True`` by ``regenerate_hint``. The ``pack`` node
    #: reads it and prepends the tenant's ``regenerate_hint_prompt``
    #: to the system message on the next ``generate`` attempt.
    regenerate_hint_active: bool

    # ── Plan 016 streaming buffer (D-7 buffered-then-flush) ──
    #: The ``generate`` node no longer calls ``emit_token``
    #: directly; it appends tokens here. ``finalize`` drains this
    #: list with one ``emit_token`` per entry so the chat-api wire
    #: sees the same sequence of ``token`` XADDs it has always
    #: received. A regenerate branch clears this list before the
    #: second generate attempt so only the final answer is flushed.
    buffered_tokens: list[str]

    # ── Plan 017: Multi-turn history (Phase E) ────────
    #: Accumulating list of ``{"role": "user"|"assistant", "content": str}``
    #: messages that survive across ``graph.invoke`` calls sharing the
    #: same ``session_id`` (wired to LangGraph's ``thread_id`` in
    #: :mod:`app.tasks.query`). The ``operator.add`` reducer appends
    #: each turn's ``persist_turn`` output to whatever the checkpointer
    #: loaded from the prior turn, so ``pack`` can splice history into
    #: ``[system] + history + [current_user]`` without the task layer
    #: needing to know about turn bookkeeping. ``_build_initial_state``
    #: deliberately **does not** populate this field — leaving it to
    #: the checkpointer + reducer avoids double-accumulation on resume.
    #: Non-session (anonymous) runs never load checkpoints, so the
    #: reducer starts from an empty list and the field is effectively
    #: a one-turn scratchpad.
    history: Annotated[list[dict], operator.add]

    # ── Plan 019: Intent classification ──────────────────────────────
    #: LLM-classified query route. One of:
    #:   "rag"     — vector hybrid search (default RAG flow)
    #:   "nl2sql"  — structured DB lookup (shares RAG retrieval until NL2SQL node lands)
    #:   "general" — LLM self-knowledge, no retrieval needed
    #: Populated by ``analyze``; ``_decide_after_analyze`` routes from here.
    intent: str
    #: Optional LLM KPI contract. This is deliberately explicit and is
    #: not inferred from free-form user text.
    kpi_event_type: str
    kpi_intent: str
    
    # ── Final outputs (consumed by the task) ─────────
    answer: str
    sources: list[dict]
    follow_up_questions: list[str]
    metadata: dict
