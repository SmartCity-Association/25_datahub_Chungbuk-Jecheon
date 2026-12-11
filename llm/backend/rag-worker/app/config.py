from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# NOTE: Plan 015 introduces a ``tenant_id`` setting whose permitted
# values come from :mod:`app.graphs` / :mod:`app.prompts` registries.
# Those packages in turn import from this module (``retrieve`` node
# reads ``settings.retrieval_mode``) so a naive ``from app.graphs
# import list_tenants`` at the top here would create a circular.
# :class:`Settings` validates ``tenant_id`` *lazily* inside a
# ``model_validator`` so by the time the lambda runs, the partially
# initialised ``app.config`` module is already in ``sys.modules`` and
# the registry imports resolve. :mod:`app.graphs.base_nodes`
# cooperates by deferring its ``from app.config import settings`` to
# function bodies.


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env.local", ".env"),
        # env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    app_name: str = "rag-worker"
    debug: bool = False

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_concurrency: int = 2

    # PostgreSQL (sync driver for Celery workers)
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "llm_rag"
    postgres_user: str = "llm_user"
    postgres_password: str = ""

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Dedicated SELECT-only PostgreSQL role for NL2SQL. An empty URL keeps
    # ordinary RAG available while the NL2SQL branch fails closed.
    nl2sql_database_url: str = ""
    nl2sql_schema: str = "nl2sql"
    # Include the 46 datamart tables with room for uploaded CSV datasets.
    nl2sql_candidate_limit: int = Field(default=100, ge=1, le=100)
    nl2sql_result_limit: int = Field(default=500, ge=1, le=5000)
    nl2sql_statement_timeout_ms: int = Field(default=3000, ge=100, le=120_000)
    # The model chooses accessible datasets and keys; no pair registration.
    nl2sql_join_enabled: bool = True
    # External datamart (PostgreSQL/PostGIS) registered in 문서관리 as
    # data_source_type='datamart'. NL2SQL questions about those tables run here
    # instead of NL2SQL_DATABASE_URL. Any missing value keeps the datamart out
    # of the catalog; the ordinary NL2SQL path is unaffected.
    datamart_host: str = ""
    datamart_port: int = 5432
    datamart_user: str = ""
    datamart_password: str = ""
    datamart_database: str = ""
    datamart_schema: str = "public"
    # disable | allow | prefer | require | verify-ca | verify-full
    datamart_sslmode: str = "require"
    datamart_connect_timeout_sec: int = Field(default=5, ge=1, le=60)

    @property
    def datamart_configured(self) -> bool:
        return bool(self.datamart_host and self.datamart_user and self.datamart_password and self.datamart_database)

    # Accept old dotenv files during migration, but never use this value.
    legacy_join_relations: str | None = Field(
        default=None, validation_alias="NL2SQL_JOIN_RELATIONS", exclude=True, repr=False,
    )

    # Redis (for Pub/Sub streaming)
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""

    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    # ── Plan 017: LangGraph checkpointer (Phase E) ────────
    # Redis db/3 is reserved for multi-turn conversation checkpoints.
    # db/0 = app, db/1 = celery broker, db/2 = celery backend, db/3 = checkpointer.
    # ``checkpoint_ttl_sec`` is applied to every checkpoint / blob / write key
    # on each ``put`` so an inactive thread ages out after 24h; a follow-up
    # turn resets the TTL. The chat-api ``DELETE /conversations/{cid}`` hook
    # short-circuits the TTL by dispatching ``rag.cleanup_session`` which
    # calls ``checkpointer.delete_thread`` (SCAN + UNLINK).
    redis_db_checkpoint: int = 3
    checkpoint_ttl_sec: int = 86400

    @property
    def redis_checkpoint_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db_checkpoint}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db_checkpoint}"

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    # Hybrid collection: named dense (``dense``) + sparse (``sparse``)
    # vectors.  KURE-v1 → 1024 dims.
    qdrant_collection: str = "rag_chunks"
    embed_dim: int = 1024

    # ── OpenAI-compatible model endpoints ─────────────────
    # Works with both the public OpenAI API and self-hosted vLLM.
    # For vLLM: set base_url to the vLLM endpoint and use a dummy
    # api_key (vLLM ignores it).  For public OpenAI: leave base_url
    # empty and set a real api_key.
    openai_api_key: str = ""
    openai_llm_base_url: str = ""
    openai_embed_base_url: str = ""
    openai_embed_model: str = "text-embedding-3-small"
    openai_chat_model: str = "gpt-4o-mini"
    # Keep intent, dataset selection and SQL generation independent of a
    # model server's sampling defaults. Both public and admin chat use this.
    openai_chat_temperature: float = Field(default=0.0, ge=0.0, le=2.0)

    # RAG parameters
    retrieval_top_k: int = 10
    rerank_top_k: int = 5

    # ── Plan 014: Hybrid Search (BM25 sparse + dense + RRF) ───
    # ``retrieval_mode`` is the operational rollback switch — flip to
    # ``dense`` and ``tasks/query.py`` falls back to the Plan 013
    # single-vector path without touching the wire contract.
    # ``sparse_provider`` is the extension point (Protocol + factory
    # in ``app.providers``); only ``bm25`` is wired today, future
    # entries (e.g. SPLADE, Korean morphological BM25) plug in here.
    # ``rrf_k`` follows Cormack et al. (2009). Dense/sparse weights follow
    # the prefetch order in ``QdrantRetriever.hybrid_search`` and give exact
    # BM25 keyword matches a modest advantage for administrative documents.
    # ``hybrid_prefetch_limit`` caps candidates per leg before fusion.
    retrieval_mode: Literal["dense", "hybrid"] = "hybrid"
    sparse_provider: Literal["bm25"] = "bm25"
    sparse_model: str = "Qdrant/bm25"
    rrf_k: int = 60
    rrf_dense_weight: float = 0.4
    rrf_sparse_weight: float = 0.6
    hybrid_prefetch_limit: int = 20

    # ── Plan 015: Tenant profile (LangGraph + prompts) ────────
    # Binds one rag-worker container to exactly one tenant. The
    # value must match a key registered in ``app.graphs`` AND in
    # ``app.prompts``; ``_validate_tenant`` below enforces both.
    # Adding a new tenant is a three-file change — see the header
    # of :mod:`app.graphs`.
    tenant_id: str = "chungbuk-do"
    rag_queue_name: str = "rag"
    prompt_version: str = "chungbuk-do-v1"
    rag_workflow_version: str = "agentic-rag-v1"

    # ── Reranker (BGE-Reranker-v2-m3 via vLLM) ──────────────
    # ``reranker_url`` targets the vLLM server started by
    # ``engines/reranker-engine.sh`` on port 8140.
    # ``rerank_provider`` picks the implementation:
    # ``local`` — HTTP call to vLLM /rerank (production).
    # ``openai`` — LLM-as-judge fallback for dev without GPU.
    # ``noop``  — passthrough rollback.
    reranker_url: str = "http://localhost:8140"
    reranker_model: str = "reranker-model"
    rerank_provider: Literal["local", "openai", "noop"] = "local"

    # Relevance check — each hit's rerank score must meet this threshold
    # to be included in the answer context and sources. If none pass,
    # the DAG retries via ``query_rewrite`` up to ``rewrite_max``, then falls back
    # without document context. BGE-Reranker
    # scores are calibrated roughly on [-10, 10] but the vLLM
    # response normalises to [0, 1]; 0.3 keeps the rewrite rate
    # bounded while still catching clearly off-topic results.
    relevance_threshold: float = 0.3

    # Hallucination check (Plan 016 D-4 LLM-as-judge) — the LLM's
    # 0~1 score for whether the answer is grounded in the sources.
    # Below → the DAG routes through ``regenerate_hint`` once.
    hallucination_threshold: float = 0.5

    # Loop caps (Plan 011 §5 Q5) — each 1 means "try once more, then
    # give up". Exposed as settings (instead of hard-coded) so an
    # operator can temporarily crank regeneration up to 2 while
    # investigating a quality regression without a code deploy.
    rewrite_max: int = 1
    regenerate_max: int = 1

    # ── Safety: SGuard input guard + output PII masking ──────────────
    # 입력 가드: SGuard JailbreakFilter(SamsungSDS-Research/
    # SGuard-JailbreakFilter-2B-v1)를 vLLM(OpenAI 호환)으로 서빙하고,
    # 사용자 질의에서 프롬프트 인젝션 / 악성·공격 구문을 탐지한다.
    # ``unsafe``로 판정되면 메인 LLM 호출 전에 차단하고 고정 안내
    # 메시지를 반환한다. ``sguard_enabled=False``면 가드 노드는
    # 통과(passthrough)하므로 점진 롤아웃이 가능하다. ``sguard_fail_open``
    # 은 SGuard 호출 실패 시 정책으로, True면 가용성 우선(통과 + 로깅).
    sguard_enabled: bool = False
    sguard_base_url: str = ""
    sguard_model: str = "jailbreak-model"
    sguard_timeout: int = 10
    sguard_unsafe_threshold: float = 0.6
    sguard_fail_open: bool = True

    # 출력 가드: LLM 답변에서 개인정보 / 민감정보를 규칙·정규식 기반으로
    # 마스킹한다. 매칭된 부분만 부분 노출 마스킹하고 나머지는 그대로
    # 전달한다. ``False``면 ``output_guard`` 노드는 답변을 변경하지 않는다.
    pii_filter_enabled: bool = True

    # ── Plan 018: Follow-up questions + highlighted source snippets ────
    # ``follow_up_count`` caps how many suggestions the LLM-backed
    # ``suggest_follow_ups`` node returns; anything above this is
    # trimmed after parsing. ``follow_up_max_chars`` truncates each
    # individual question so a runaway model output can't balloon
    # the SSE ``follow_up`` payload. ``highlight_window_chars`` is the
    # width of the sliding window used by ``_build_sources`` to pick
    # the densest question-token match inside each chunk; chunks
    # shorter than this keep ``highlighted_content = None`` so the
    # UI can fall back to rendering ``chunk_content`` directly.
    follow_up_count: int = 3
    follow_up_max_chars: int = 60
    # Preserve complete region/period/dataset conditions; discard overlong
    # NL2SQL suggestions instead of truncating their meaning.
    nl2sql_follow_up_max_chars: int = Field(default=160, ge=1, le=1000)
    highlight_window_chars: int = 160

    # HTTP client
    http_timeout: int = 120
    http_max_connections: int = 100
    # Langfuse (optional)
    langfuse_base_url: str = ""
    langfuse_host: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    @property
    def langfuse_url(self) -> str:
        return self.langfuse_base_url or self.langfuse_host
    # ── Langfuse Prompt Management ─────────────────────
    # 트레이싱 인증 정보와 프롬프트 관리는 의도적으로 서로 독립적으로 동작한다.
    # ``auto``는 이 플래그가 활성화되어 있고
    # Langfuse 인증 정보가 설정된 경우에만 Langfuse 프롬프트를 선택한다.
    langfuse_prompt_enabled: bool = True
    prompt_provider: Literal["auto", "local", "langfuse"] = "auto"
    langfuse_prompt_label: str = "production"
    langfuse_prompt_prefix: str = "rag"
    langfuse_prompt_cache_ttl_sec: int = 300
    langfuse_prompt_max_retries: int = 2
    langfuse_prompt_fetch_timeout_sec: int = 10
    langfuse_prompt_fallback_enabled: bool = True
    langfuse_prompt_prefetch_enabled: bool = True

    # ── Streaming (Plan 009 D-7) ─────────────────────────
    # Worker XADDs into ``stream:{stream_id}`` with MAXLEN ~ N and EXPIREs
    # the key after ``stream_ttl_sec`` so chat-api can survive a worker
    # crash without orphaning Redis memory.
    stream_maxlen: int = 2_000
    stream_ttl_sec: int = 300

    @model_validator(mode="after")
    def _validate_tenant(self) -> "Settings":
        """Ensure ``tenant_id`` is registered in both registries.

        Imports are intentionally function-local because
        :mod:`app.graphs` transitively depends on ``settings`` (the
        :func:`app.graphs.base_nodes.retrieve` node reads
        ``settings.retrieval_mode``). Deferring the import to
        validator execution time lets the circular resolve — by then
        ``app.config`` is far enough along to export the ``Settings``
        class, and the registry modules' function bodies (not their
        top-level imports) are what touch the settings singleton.
        """
        from app.graphs import list_tenants as _list_graphs
        from app.prompts import list_tenants as _list_prompts

        graphs = _list_graphs()
        prompts = _list_prompts()
        if self.tenant_id not in graphs:
            raise ValueError(
                f"Unknown tenant_id={self.tenant_id!r}: no graph registered; known graph tenants: {graphs}"
            )
        if self.tenant_id not in prompts:
            raise ValueError(
                f"Unknown tenant_id={self.tenant_id!r}: no prompt bundle registered; known prompt tenants: {prompts}"
            )
        return self


settings = Settings()
