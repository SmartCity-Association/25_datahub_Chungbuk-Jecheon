import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


def _coerce_debug_env(v: object) -> bool:
    """Bool from env; treat unexpanded shell placeholders (e.g. from Compose) as False."""
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    if isinstance(v, str):
        s = v.strip().lower()
        if "${" in s:
            return False
        if s in ("true", "1", "yes", "on"):
            return True
        if s in ("false", "0", "no", "off", ""):
            return False
    return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        # Unknown env vars must not crash the app; some deployments set
        # STREAM_TIMEOUT alongside STREAM_TIMEOUT_SEC and pydantic-settings
        # treats the legacy alias as extra input otherwise.
        extra="ignore",
        populate_by_name=True,
    )

    app_name: str = "chat-api"
    debug: bool = False
    swagger_ui_enabled: bool = True
    tenant_id: str = "chungbuk-do"
    tenant_name: str = "충청북도"

    @field_validator("debug", mode="before")
    @classmethod
    def _debug_from_env(cls, v: object) -> bool:
        return _coerce_debug_env(v)

    @field_validator("swagger_ui_enabled", mode="before")
    @classmethod
    def _swagger_ui_enabled_from_env(cls, v: object) -> bool:
        return _coerce_debug_env(v)

    # Nginx strips the ``/api/chat`` prefix before forwarding, so the app
    # believes it is served from ``/``. Setting ``root_path`` makes Swagger
    # UI / ReDoc / OpenAPI generate prefixed URLs that match what the
    # browser actually sees through the gateway.
    root_path: str = ""

    # Server
    host: str = "0.0.0.0"
    port: int = 8001
    workers: int = 4

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "llm_rag"
    postgres_user: str = "llm_user"
    postgres_password: str = ""
    db_pool_size: int = 20
    db_max_overflow: int = 10
    db_pool_recycle: int = 300

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_max_connections: int = 50

    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    # Celery (dispatch tasks to rag-worker)
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    rag_queue_name: str = "rag"
    ingest_queue_name: str = "ingest"

    # User conversation file uploads. Sizes are configured in MB for ops
    # readability and converted to bytes at validation time.
    chat_upload_dir: str = "/tmp/uploads"
    chat_upload_max_files: int = 5
    chat_upload_max_file_size_mb: int = 30
    chat_upload_max_total_size_mb: int = 100
    chat_ingest_job_ttl_seconds: int = 24 * 60 * 60
    chat_upload_allowed_extensions: tuple[str, ...] = ("pdf", "docx")

    object_storage_url: str = "http://localhost:9000"
    object_storage_key: str = ""
    object_storage_secret: str = ""
    object_storage_region: str = "us-east-1"
    object_storage_bucket: str = "ingest-documents"

    @property
    def chat_upload_max_file_size_bytes(self) -> int:
        return self.chat_upload_max_file_size_mb * 1024 * 1024

    @property
    def chat_upload_max_total_size_bytes(self) -> int:
        return self.chat_upload_max_total_size_mb * 1024 * 1024

    # Langfuse (optional)
    langfuse_base_url: str = ""
    langfuse_host: str = ""
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""

    @property
    def langfuse_url(self) -> str:
        return self.langfuse_base_url or self.langfuse_host

    # ── Streaming (Plan 009 D-12) ────────────────────────
    # All seven knobs come with sensible defaults so existing deployments
    # do not need new env vars to upgrade.
    stream_heartbeat_sec: int = 15
    stream_block_ms: int = 14_000
    stream_queue_maxsize: int = 256
    stream_maxlen: int = 2_000
    stream_ttl_sec: int = 300
    stream_replay_window_sec: int = 300
    # Plan 009 D-12: ``stream_timeout_sec`` is the canonical name; the legacy
    # ``stream_timeout`` env var (Plan 005) is kept as an alias so that
    # existing deployments do not need to rename their env entry.
    # Canonical name is ``stream_timeout_sec``. The legacy ``STREAM_TIMEOUT``
    # env var is honoured below via a model_validator so existing deployments
    # that still set it keep working without colliding with the
    # ``stream_timeout`` attribute name used by pydantic-settings extras.
    stream_timeout_sec: int = 300

    @model_validator(mode="before")
    @classmethod
    def _legacy_stream_timeout(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        # Accept the legacy STREAM_TIMEOUT env var only when the canonical one
        # is not explicitly set (by env or .env).
        if "stream_timeout_sec" not in data and "STREAM_TIMEOUT_SEC" not in data:
            legacy = data.pop("stream_timeout", None)
            if legacy is None:
                legacy = os.environ.get("STREAM_TIMEOUT")
            if legacy is not None and str(legacy).strip() != "":
                data["stream_timeout_sec"] = legacy
        else:
            data.pop("stream_timeout", None)
        return data

    # Auth
    jwt_secret_key: str = Field(min_length=32, pattern=r"\S")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    # Plan 007 D-1: anonymous tokens are issued by POST /auth/anonymous and
    # are deliberately short-lived; losing one is cheap (just request another).
    anon_jwt_expire_hours: int = 24
    # Plan 007 D-11: escape hatch for local dev / fast prototyping. When False,
    # `get_current_user` returns a fixed sentinel user without touching the
    # token. Production deployments must set AUTH_ENABLED=true (the default).
    auth_enabled: bool = True
    # Comma-separated API keys accepted only by public /rag/query endpoints
    # for server-to-server integrations. Browser/admin UI calls continue to
    # use Bearer JWTs.
    rag_query_api_keys: str = ""
    # 관리자는 포털 SSO access token을 X-SSO-Access-Token 헤더로 보낸다. chat-api는 이 토큰을
    # 포털 검증 API로 확인하고, 통과한 요청만 관리자 검색 범위(공개·비공개 문서)를 쓴다.
    # URL이 비어 있으면 기능을 끄고 헤더를 무시한다.
    portal_admin_verify_url: str = ""
    # 검증 응답의 permissions에 이 값이 있어야 관리자로 본다.
    portal_admin_required_permission: str = "admin.access"
    portal_admin_verify_connect_timeout_sec: float = 2.0
    portal_admin_verify_timeout_sec: float = 3.0
    # 성공 결과 캐시. 토큰 만료 시각이 더 가까우면 그 시각까지만 둔다.
    portal_admin_cache_ttl_sec: int = 30
    # 거부 결과 캐시. 잘못된 토큰이 반복돼도 포털을 매번 부르지 않게 한다.
    portal_admin_reject_cache_ttl_sec: int = 5

    # token
    days_count: int = 1
    limit_value: int = 1000000
    # ModelOps
    # Shared with scripts/modelops/deploy_model.py and rollback_model.py.
    model_status_path: str = str(REPO_ROOT / "infra" / "modelops" / "model-status.json")
    model_status_source: Literal["file", "mlflow"] = "file"
    model_status_mlflow_uri: str = ""
    model_status_model_name: str = "llm-model"
    model_status_llm_health_url: str = ""
    model_status_mlflow_username: str = ""
    model_status_mlflow_password: str = ""
    model_status_mlflow_token: str = ""
    model_status_llm_api_key: str = ""
    model_status_poll_interval: float = Field(default=3, gt=0, le=60)
    model_status_request_timeout: float = Field(default=2, gt=0, le=30)
    model_status_heartbeat_ttl: float = Field(default=60, gt=0, le=300)
    model_status_cache_ttl: float = Field(default=10, gt=0, le=300)

    @model_validator(mode="after")
    def validate_remote_model_status(self):
        if self.model_status_source == "mlflow":
            for name in ("model_status_mlflow_uri", "model_status_llm_health_url"):
                value = urlsplit(getattr(self, name))
                if value.scheme not in {"http", "https"} or not value.hostname:
                    raise ValueError(f"{name} must be an explicit HTTP(S) URL in mlflow mode")
        return self


settings = Settings()
