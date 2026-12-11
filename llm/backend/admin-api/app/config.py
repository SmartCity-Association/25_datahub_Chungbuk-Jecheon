from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _coerce_debug_env(v: object) -> bool:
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
        extra="ignore",
    )

    app_name: str = "admin-api"
    debug: bool = False
    tenant_id: str = "chungbuk-do"
    tenant_name: str = "충청북도"

    @field_validator("debug", mode="before")
    @classmethod
    def _debug_from_env(cls, v: object) -> bool:
        return _coerce_debug_env(v)

    # Matches the ``/api/admin`` prefix stripped by Nginx so Swagger UI
    # assets resolve correctly when accessed via the gateway.
    root_path: str = ""

    # Server
    host: str = "0.0.0.0"
    port: int = 8003
    workers: int = 2

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "llm_rag"
    postgres_user: str = "llm_user"
    postgres_password: str = ""
    db_pool_size: int = 10
    db_max_overflow: int = 5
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
    redis_max_connections: int = 20

    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    # Celery (dispatch datasource ingest jobs to ingest-worker)
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    ingest_queue_name: str = "ingest"

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection: str = "rag_chunks"

    # Datasource ingest uploads
    max_upload_size_mb: int = 100
    upload_dir: str = "/tmp/uploads"

    # Object storage (RustFS / S3-compatible)
    object_storage_url: str = "http://localhost:9000"
    object_storage_public_url: str = "http://localhost:9000"
    object_storage_key: str = ""
    object_storage_secret: str = ""
    object_storage_region: str = "us-east-1"
    object_storage_bucket: str = "ingest-documents"
    object_storage_prefix: str = ""
    document_download_expires_seconds: int = 3600

    # Datamart (external PostgreSQL/PostGIS, read-only). One fixed connection
    # configured by environment; the admin only types a table name. Leave host
    # empty to turn the datamart registration off. Prefer an account that only
    # has SELECT; the connection is read-only on our side regardless.
    datamart_host: str = ""
    datamart_port: int = 5432
    datamart_user: str = ""
    datamart_password: str = ""
    datamart_database: str = ""
    datamart_schema: str = "public"
    # disable | allow | prefer | require | verify-ca | verify-full
    datamart_sslmode: str = "require"
    datamart_connect_timeout_sec: float = 3.0
    datamart_read_timeout_sec: float = 5.0
    # Per-statement limit for reading a text column's distinct values at
    # registration. Kept below datamart_read_timeout_sec so the server cancels
    # first and only the value hints are skipped, not the registration.
    datamart_value_scan_timeout_ms: int = 3000

    # Auth
    auth_enabled: bool = False
    jwt_secret_key: str = Field(min_length=32, pattern=r"\S")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30

    auth_bff_enabled: bool = True
    auth_session_cookie_name: str = "admin_session"
    auth_session_ttl_seconds: int = 8 * 60 * 60
    auth_session_cookie_secure: bool = False
    auth_session_cookie_samesite: str = "lax"
    auth_session_cookie_domain: str = ""
    auth_csrf_enabled: bool = True
    auth_csrf_cookie_name: str = "admin_csrf"
    auth_csrf_header_name: str = "X-CSRF-Token"
    auth_oidc_redirect_uri: str = "http://localhost:8003/auth/callback"
    auth_frontend_redirect_url: str = "http://localhost:5173/admin"

    # Central SSO (OIDC Authorization Code + PKCE). The partner client values
    # (client id/secret/audience) are issued by the portal after our login,
    # callback and backchannel logout URLs are registered, so they have no
    # working defaults. Callback and frontend redirect URLs reuse the
    # auth_oidc_redirect_uri / auth_frontend_redirect_url settings above.
    sso_issuer_url: str = ""
    sso_client_id: str = ""
    sso_client_secret: str = ""
    sso_audience: str = ""
    sso_scope: str = "openid cb-partner-profile"
    sso_max_age_seconds: int = 28800
    sso_algorithm: str = "RS256"
    sso_http_timeout_seconds: float = 5.0
    sso_jwks_cache_seconds: int = 3600
    sso_jwks_min_refetch_seconds: int = 30
    sso_clock_skew_seconds: int = 5
    sso_login_state_ttl_seconds: int = 600
    sso_logout_token_max_age_seconds: int = 300
    sso_logout_jti_ttl_seconds: int = 600
    # Every SSO login gets these organization scopes (comma separated).
    sso_organization_codes: str = "chungbuk"

    # Admin chat service token
    admin_chat_access_token_expire_minutes: int = 30
    admin_chat_refresh_token_years: int = 99
    admin_chat_refresh_cookie_name: str = "admin_chat_refresh"
    admin_chat_super_admin_id: str = "cb_admin"

    @property
    def sso_oidc_base_url(self) -> str:
        return f"{self.sso_issuer_url.rstrip('/')}/protocol/openid-connect"

    @property
    def sso_authorization_url(self) -> str:
        return f"{self.sso_oidc_base_url}/auth"

    @property
    def sso_token_url(self) -> str:
        return f"{self.sso_oidc_base_url}/token"

    @property
    def sso_end_session_url(self) -> str:
        return f"{self.sso_oidc_base_url}/logout"

    @property
    def sso_jwks_url(self) -> str:
        return f"{self.sso_oidc_base_url}/certs"

    @property
    def sso_organization_code_list(self) -> tuple[str, ...]:
        codes = (code.strip() for code in self.sso_organization_codes.split(","))
        return tuple(dict.fromkeys(code for code in codes if code))

    # External service URLs
    chat_service_url: str = "http://localhost:8001"

    # External admin menu links. Keep these as simple URLs so Admin API
    # remains a portal surface instead of reimplementing Langfuse/Grafana.
    langfuse_prompts_url: str = ""
    langfuse_traces_url: str = ""
    langfuse_datasets_url: str = ""
    langfuse_evaluations_url: str = ""
    grafana_service_dashboard_url: str = ""
    grafana_infra_dashboard_url: str = ""
    grafana_llm_dashboard_url: str = ""
    grafana_user_kpi_dashboard_url: str = ""
    mlflow_models_url: str = ""

    # Token limit (RAG token usage guard; mirrors chat-api's own setting so
    # both services agree on the same limit for the tenant)
    days_count: int = 1
    limit_value: int = 1000000


settings = Settings()
