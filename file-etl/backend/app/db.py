from datetime import datetime, timezone
from uuid import uuid4

from geoalchemy2 import Geometry
from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, create_engine, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import DATABASE_URL

engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=8, max_overflow=8, connect_args={"connect_timeout": 10})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def now():
    return datetime.now(timezone.utc)


def uuid():
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class Upload(Base):
    __tablename__ = "uploads"
    __table_args__ = {"schema": "public"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid)
    filename: Mapped[str] = mapped_column(Text)
    path: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(32), default="uploaded")
    analysis: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = {"schema": "datasrc"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid)
    upload_id: Mapped[str] = mapped_column(ForeignKey("public.uploads.id"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(100), default="기타")
    entity_type: Mapped[str] = mapped_column(String(120), index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    mapping: Mapped[list] = mapped_column(JSONB)
    options: Mapped[dict] = mapped_column(JSONB, default=dict)
    record_count: Mapped[int] = mapped_column(BigInteger, default=0)
    error_count: Mapped[int] = mapped_column(BigInteger, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = {"schema": "public"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasrc.datasets.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    total_rows: Mapped[int] = mapped_column(BigInteger, default=0)
    processed_rows: Mapped[int] = mapped_column(BigInteger, default=0)
    error_count: Mapped[int] = mapped_column(BigInteger, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_samples: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Record(Base):
    __tablename__ = "records"
    __table_args__ = (Index("ix_records_dataset_id_id", "dataset_id", "id"), {"schema": "datasrc"})
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasrc.datasets.id", ondelete="CASCADE"), index=True)
    entity_id: Mapped[str] = mapped_column(String(300), unique=True)
    properties: Mapped[dict] = mapped_column(JSONB)
    geometry_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    geometry = mapped_column(Geometry("GEOMETRY", srid=4326, spatial_index=True), nullable=True)


class CrawlSource(Base):
    __tablename__ = "crawl_sources"
    __table_args__ = {"schema": "public"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    catalog_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    url: Mapped[str] = mapped_column(Text)
    mode: Mapped[str] = mapped_column(String(16), default="direct")
    link_selector: Mapped[str] = mapped_column(String(500), default="a[href]")
    detail_link_selector: Mapped[str] = mapped_column(String(500), default="", server_default=text("''"))
    max_pages: Mapped[int] = mapped_column(Integer, default=3, server_default=text("3"))
    filename_pattern: Mapped[str] = mapped_column(String(300), default="*")
    category: Mapped[str] = mapped_column(String(100), default="기타")
    interval_minutes: Mapped[int] = mapped_column(Integer, default=1440)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    max_files: Mapped[int] = mapped_column(Integer, default=10)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class CrawlRun(Base):
    __tablename__ = "crawl_runs"
    __table_args__ = {"schema": "public"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("public.crawl_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    source_name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    trigger: Mapped[str] = mapped_column(String(16), default="manual")
    discovered_count: Mapped[int] = mapped_column(Integer, default=0)
    downloaded_count: Mapped[int] = mapped_column(Integer, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CrawlFile(Base):
    __tablename__ = "crawl_files"
    __table_args__ = {"schema": "public"}
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("public.crawl_sources.id", ondelete="SET NULL"), nullable=True, index=True)
    source_name: Mapped[str] = mapped_column(String(200))
    run_id: Mapped[str] = mapped_column(ForeignKey("public.crawl_runs.id"), index=True)
    upload_id: Mapped[str] = mapped_column(ForeignKey("public.uploads.id"), index=True)
    filename: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    download_url: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    analysis_status: Mapped[str] = mapped_column(String(32), default="analyzed")


class CrawlResource(Base):
    __tablename__ = "crawl_resources"
    __table_args__ = (UniqueConstraint("source_id", "url_hash", name="uq_crawl_resource_url"), {"schema": "public"})
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("public.crawl_sources.id", ondelete="CASCADE"), index=True)
    url_hash: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(Text)
    etag: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_modified: Mapped[str | None] = mapped_column(Text, nullable=True)
    sha256: Mapped[str] = mapped_column(String(64))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ApiKey(Base):
    __tablename__ = "api_key"
    __table_args__ = (CheckConstraint("id = 1", name="api_key_singleton"), {"schema": "public"})
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    key_hash: Mapped[str] = mapped_column(String(64))
    prefix: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


def init_db():
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_records_geography ON datasrc.records USING gist ((geometry::geography))"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS uq_crawl_source_active_run ON public.crawl_runs(source_id) WHERE status IN ('queued','running')"))


def get_db():
    with SessionLocal() as session:
        yield session
