-- ============================================================
-- ingest-worker: 문서/청크 메타데이터 테이블
-- 관리자 대시보드, 중복 검사, 출처 원문 조회에 사용
--
-- 01_init_schema.sql 도 ingest 스키마를 만들지만, 이미 돌아가는 DB에
-- 이 파일만 수동 적용할 때를 위해 스키마 생성을 포함합니다.
-- ============================================================

CREATE SCHEMA IF NOT EXISTS ingest;

CREATE TABLE IF NOT EXISTS ingest.documents (
    document_id     UUID PRIMARY KEY,
    document_title  TEXT NOT NULL,
    source_path     TEXT NOT NULL,
    source_type     VARCHAR(20) NOT NULL,
    checksum        VARCHAR(64) NOT NULL,
    parser          VARCHAR(30),
    department      TEXT,
    business_name   TEXT,
    year            INTEGER,
    region          TEXT,
    document_type   TEXT,
    access_scope    TEXT[] DEFAULT '{citizen}',
    data_source_type VARCHAR(20) DEFAULT 'document',
    published_date  DATE,
    effective_date  DATE,
    version         VARCHAR(20),
    business_domain TEXT,
    object_key      TEXT,
    parser_metadata JSONB DEFAULT '{}'::jsonb,
    chunk_count     INTEGER DEFAULT 0,
    status          VARCHAR(20) DEFAULT 'indexed',
    indexed_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ingest.chunks (
    chunk_id        UUID PRIMARY KEY,
    document_id     UUID REFERENCES ingest.documents(document_id) ON DELETE CASCADE,
    chunk_index     INTEGER NOT NULL,
    content         TEXT NOT NULL,
    section_title   TEXT,
    page_numbers    INTEGER[],
    is_table        BOOLEAN DEFAULT FALSE,
    keywords        TEXT[],
    access_scope    TEXT[],
    chunk_strategy  TEXT,
    chunk_strategy_version TEXT,
    semantic_threshold DOUBLE PRECISION,
    applied_strategy TEXT,
    fallback_reason TEXT,
    fallback_collection TEXT,
    target_collection TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_documents_checksum ON ingest.documents (checksum);
CREATE INDEX IF NOT EXISTS idx_documents_status ON ingest.documents (status);
CREATE INDEX IF NOT EXISTS idx_documents_year ON ingest.documents (year);
CREATE INDEX IF NOT EXISTS idx_documents_department ON ingest.documents (department);
CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON ingest.chunks (document_id);
