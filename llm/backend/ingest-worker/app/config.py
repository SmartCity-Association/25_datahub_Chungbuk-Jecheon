from pydantic_settings import BaseSettings, SettingsConfigDict

TENANT_ORGANIZATION_CODES = {
    "chungbuk-do": "chungbuk",
    "jecheon-si": "jecheon",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env.local", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ingest-worker"
    debug: bool = False
    tenant_id: str = "chungbuk-do"
    tenant_name: str = "충청북도"

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_concurrency: int = 4
    ingest_queue_name: str = "ingest"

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

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""

    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    # Qdrant (hybrid dense+sparse; dense size must match embedding model)
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection: str = "rag_chunks"
    embed_dim: int = 1024
    sparse_model: str = "Qdrant/bm25"

    # OpenAI-compatible endpoints (works with vLLM and public OpenAI)
    openai_api_key: str = ""
    openai_llm_base_url: str = ""
    openai_embed_base_url: str = ""
    openai_embed_model: str = "text-embedding-3-small"

    # Chunking defaults
    chunk_size: int = 512
    chunk_overlap: int = 64
    table_chunk_size: int = 4096
    table_chunk_max_rows: int = 50
    table_chunk_overlap_rows: int = 0
    chunk_strategy: str = "semantic-kure-v1"
    chunk_strategy_version: str = "v1"
    # [수정 이유] 기본값(threshold 0.78, min_chunk_size 120)에서 여행/홍보성 브로슈어
    # 문체처럼 문장마다 화제가 빨리 바뀌는 문서는 min_chunk_size를 넘기자마자 바로
    # 다음 문장에서 유사도가 threshold 밑으로 떨어져 청크가 min_chunk_size 바로 위
    # (100~200자대)에서 계속 멈추는 문제가 실측 확인됨(충북호수여행.pdf 등, max_size
    # 512자에 한참 못 미침). threshold를 낮추고 min_chunk_size를 올려 청크가 더 크게
    # 뭉치도록 조정.
    semantic_threshold: float = 0.7
    semantic_min_chunk_size: int = 300
    semantic_chunking_fallback_enabled: bool = True

    # Upload
    upload_dir: str = "/tmp/uploads"

    # HTTP client
    http_timeout: int = 300
    http_max_connections: int = 50
    # Langfuse (optional)
    langfuse_base_url: str = ""
    langfuse_host: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    @property
    def langfuse_url(self) -> str:
        return self.langfuse_base_url or self.langfuse_host

    # Object Storage (RustFS / S3-compatible)
    object_storage_url: str = "http://localhost:9000"
    object_storage_key: str = ""
    object_storage_secret: str = ""
    object_storage_bucket: str = "ingest-documents"
    object_storage_prefix: str = ""

    @property
    def organization_code(self) -> str | None:
        return TENANT_ORGANIZATION_CODES.get(self.tenant_id)

    # Parser
    kordoc_node_binary: str = "node"
    kordoc_script_path: str = ""
    kordoc_timeout_sec: int = 180
    # Non-PDF adapters remain in source, but active ingest is PDF-only.
    kordoc_formats: str = "pdf"
    pdf_fallback_min_text_chars: int = 50


settings = Settings()
