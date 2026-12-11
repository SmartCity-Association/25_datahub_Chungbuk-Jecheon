import { z } from 'zod'

/**
 * 문서 공개 범위. 백엔드 작업 2에서 배열형 access_scope(citizen/jecheon_admin/cb_admin)를
 * 단일값 open|close로 교체했다.
 *
 * 배열 응답은 받지 않는다. 마이그레이션 20260901_0009 가 기존 데이터가 남아 있으면
 * RAISE EXCEPTION 으로 실패하도록 되어 있고 컬럼도 varchar(10) 이라, 이 리비전이 적용된
 * DB에서는 배열이 올라올 수 없다(2026-09-10 로컬 DB·마이그레이션으로 확인).
 */
export const AccessScope = z.enum(['open', 'close'])
export type AccessScope = z.infer<typeof AccessScope>

/** 목록·청크 응답의 access_scope. 미설정 문서가 있어 null/undefined 를 허용한다. */
export const AccessScopeValueSchema = AccessScope.nullable().optional()

export const DocumentStatus = z.enum(['indexed', 'failed', 'disabled', 'deleted', 'superseded'])
export type DocumentStatus = z.infer<typeof DocumentStatus>

export const DocumentActionType = z.enum(['reindex', 'restore', 'reconcile', 'physical_delete'])
export type DocumentActionType = z.infer<typeof DocumentActionType>

export const DocumentActionStatus = z.enum(['queued', 'started', 'completed', 'failed'])
export type DocumentActionStatus = z.infer<typeof DocumentActionStatus>

export const DocumentActionResponseSchema = z.object({
  job_id: z.string().nullable().optional(),
  status: z.string(),
  action_type: z.string(),
  metadata: z.record(z.string(), z.unknown()).optional(),
})
export type DocumentActionResponse = z.infer<typeof DocumentActionResponseSchema>

// PATCH /documents/{id} 가 받는 키 4개 (계약 §1.5).
// description/column_list 는 공통 필드지만 실질적으로 NL2SQL 데이터셋에서만 채운다.
export const DocumentUpdateSchema = z.object({
  document_title: z.string().min(1).optional(),
  data_source_type: z.string().nullable().optional(),
  description: z.string().nullable().optional(),
  column_list: z.string().nullable().optional(),
})
export type DocumentUpdatePayload = z.infer<typeof DocumentUpdateSchema>

export const IngestJobStatus = z.enum(['queued', 'started', 'completed', 'failed'])
export type IngestJobStatus = z.infer<typeof IngestJobStatus>

// GET /documents/jobs/{task_id} 응답 — 비동기 ingest task 진행 상황
export const JobProgressSchema = z.object({
  status: z.string().optional(),
  progress: z.coerce.number().optional(), // "10" → 10
  message: z.string().optional(),
})
export type JobProgress = z.infer<typeof JobProgressSchema>

export const JobStatusSchema = z.object({
  task_id: z.string(),
  status: z.string(), // queued | started | completed | failed
  progress: JobProgressSchema.nullable().optional(),
})
export type JobStatus = z.infer<typeof JobStatusSchema>

export const DocumentSummarySchema = z.object({
  document_id: z.string(),
  document_title: z.string(),
  // 백엔드 DocumentSummary 는 두 필드를 `str | None` 으로 둔다. 데이터마트 문서는 원본 파일이 없어
  // checksum 이 항상 NULL 이다(PR #171). 키 자체는 상세 응답에 항상 실리므로 optional 은 두지 않는다.
  source_path: z.string().nullable(),
  source_type: z.string(),
  checksum: z.string().nullable(),
  parser: z.string().nullable().optional(),
  access_scope: AccessScopeValueSchema,
  is_conversation: z.boolean().default(false),
  conversation_id: z.string().nullable().optional(),
  data_source_type: z.string().nullable().optional(),
  object_key: z.string().nullable().optional(),
  organization_code: z.string().nullable().optional(),
  parser_metadata: z.record(z.string(), z.unknown()).nullable().optional(),
  chunk_count: z.number().int().default(0),
  status: z.string(),
  indexed_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
  // NL2SQL 데이터셋 전용 필드. 상세 응답(계약 §1.4)에만 있고 목록에는 없다.
  // 스키마에 없으면 서버가 내려줘도 zod 가 버려서 상세 입력란에 값이 실리지 않는다.
  column_list: z.string().nullable().optional(),
  description: z.string().nullable().optional(),
})
export type DocumentSummary = z.infer<typeof DocumentSummarySchema>

export const DocumentDetailSchema = DocumentSummarySchema
export type DocumentDetail = z.infer<typeof DocumentDetailSchema>

/**
 * GET /documents 목록 응답의 한 행.
 *
 * 백엔드가 목록 응답을 9개 필드로 트리밍하면서 `source_path`/`checksum` 이 빠졌다(계약 §1.2).
 * 상세 전용인 `DocumentSummarySchema` 로 목록을 parse 하면 두 키가 없어서 매번 실패한다.
 * 그래서 목록 전용 스키마를 따로 둔다. 상세 쪽은 두 키를 요구하되 값은 null 을 허용한다(데이터마트).
 */
export const DocumentListItemSchema = z.object({
  document_id: z.string(),
  document_title: z.string(),
  source_type: z.string(),
  data_source_type: z.string().nullable().optional(),
  access_scope: AccessScopeValueSchema,
  chunk_count: z.number().int().default(0),
  status: z.string(),
  indexed_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
})
export type DocumentListItem = z.infer<typeof DocumentListItemSchema>

export const DocumentListSchema = z.object({
  documents: z.array(DocumentListItemSchema),
  total: z.number(),
  page: z.number().optional(),
  page_size: z.number().optional(),
})
export type DocumentListResponse = z.infer<typeof DocumentListSchema>

export const DocumentStatsSchema = z.object({
  total_documents: z.number(),
  total_chunks: z.number(),
  indexed_documents: z.number(),
  failed_documents: z.number(),
  last_updated_at: z.string().nullable(),
  by_status: z.array(z.object({ status: z.string(), count: z.number() })),
  by_data_source_type: z.array(z.object({ data_source_type: z.string(), count: z.number() })),
})
export type DocumentStatsResponse = z.infer<typeof DocumentStatsSchema>

export const UploadResultSchema = z.object({
  job_id: z.string(),
  status: z.string(),
  filename: z.string(),
  content_type: z.string().nullable(),
  total_files: z.number().nullable(),
  // AS-IS: source: z.string(), organization_code: z.string()
  // TO-BE: nullable() 및 optional() 추가
  source: z.string().nullable().optional(),
  organization_code: z.string().nullable().optional(),
})
export type UploadResultResponse = z.infer<typeof UploadResultSchema>

export const DownloadUrlSchema = z.object({
  document_id: z.string(),
  object_key: z.string(),
  download_url: z.string(),
  expires_in_seconds: z.number(),
  presigned: z.boolean(),
})
export type DownloadUrlResponse = z.infer<typeof DownloadUrlSchema>

export const DocumentChunkSchema = z.object({
  chunk_id: z.string(),
  document_id: z.string(),
  chunk_index: z.number().int(),
  content: z.string(),
  section_title: z.string().nullable().optional(),
  page_numbers: z.array(z.number().int()).nullable().optional(),
  is_table: z.boolean().default(false),
  keywords: z.array(z.string()).nullable().optional(),
  access_scope: AccessScopeValueSchema,
  is_conversation: z.boolean().default(false),
  conversation_id: z.string().nullable().optional(),
  created_at: z.string().nullable().optional(),
})
export type DocumentChunk = z.infer<typeof DocumentChunkSchema>

export const DocumentChunkListSchema = z.object({
  chunks: z.array(DocumentChunkSchema),
  total: z.number(),
  page: z.number().optional(),
  page_size: z.number().optional(),
})
export type DocumentChunkListResponse = z.infer<typeof DocumentChunkListSchema>

export const DocumentVersionSchema = z.object({
  version_id: z.string(),
  document_title: z.string(),
  source_path: z.string().nullable().optional(),
  source_type: z.string().nullable().optional(),
  checksum: z.string().nullable().optional(),
  object_key: z.string().nullable().optional(),
  tenant_id: z.string().nullable().optional(),
  organization_code: z.string().nullable().optional(),
  data_source_id: z.string().nullable().optional(),
  chunk_count: z.number().int().default(0),
  status: z.string(),
  is_active: z.boolean(),
  indexed_at: z.string().nullable().optional(),
  updated_at: z.string().nullable().optional(),
  parser_metadata: z.record(z.string(), z.unknown()).nullable().optional(),
})
export type DocumentVersion = z.infer<typeof DocumentVersionSchema>

export const DocumentVersionListSchema = z.object({
  document_id: z.string(),
  versions: z.array(DocumentVersionSchema),
})
export type DocumentVersionListResponse = z.infer<typeof DocumentVersionListSchema>

export const DocumentAccessScopeUpdateSchema = z.object({
  document_id: z.string(),
  access_scope: AccessScope,
  is_conversation: z.boolean(),
  conversation_id: z.string().nullable().optional(),
  qdrant_sync: z.record(z.string(), z.unknown()),
})
export type DocumentAccessScopeUpdate = z.infer<typeof DocumentAccessScopeUpdateSchema>

/**
 * 데이터마트 등록(PR #171). 백엔드 정본은 admin-api `schemas/document.py` 의 Datamart* 모델이다.
 * 검증(validate)은 저장하지 않고 컬럼 목록과 `column_list` 초기값만 돌려준다.
 * 등록은 동기 201 이라 업로드 큐·작업 상태 polling 을 거치지 않는다.
 */
export const DATAMART_TABLE_NAME_MAX_LENGTH = 64

/**
 * 컬럼 정보(column_list) 길이의 화면 기준. 받아오는 응답에는 제한을 두지 않는다.
 * 백엔드 상한은 아직 5000자라(schemas/document.py) 넘기면 저장 시 422 가 난다.
 * 데이터마트 테이블 중 컬럼 정보가 2510자까지 나와(2026-11-11 실측) 백엔드 상한 상향을 요청할 예정이다.
 */
export const COLUMN_LIST_MAX_LENGTH = 10000

export const DatamartColumnSchema = z.object({
  name: z.string(),
  data_type: z.string(),
  column_type: z.string(),
  nullable: z.boolean(),
  comment: z.string().default(''),
})
export type DatamartColumn = z.infer<typeof DatamartColumnSchema>

export const DatamartValidateResponseSchema = z.object({
  database: z.string(),
  table_name: z.string(),
  columns: z.array(DatamartColumnSchema),
  column_list: z.string(),
})
export type DatamartValidateResponse = z.infer<typeof DatamartValidateResponseSchema>

// 서버가 extra="forbid" 라 정의되지 않은 키를 보내면 422 다. 스키마에 있는 키만 보낸다.
export const DatamartRegisterSchema = z.object({
  table_name: z.string().min(1).max(DATAMART_TABLE_NAME_MAX_LENGTH),
  document_title: z.string().max(500).nullable().optional(),
  access_scope: AccessScope.nullable().optional(),
  column_list: z.string().max(COLUMN_LIST_MAX_LENGTH).nullable().optional(),
  description: z.string().max(2000).nullable().optional(),
  organization_code: z.string().max(80).nullable().optional(),
})
export type DatamartRegisterPayload = z.infer<typeof DatamartRegisterSchema>

export const DatamartRegisterResponseSchema = z.object({
  document_id: z.string(),
  document_title: z.string(),
  data_source_type: z.string(),
  table_name: z.string(),
  source_path: z.string(),
  access_scope: AccessScope,
  organization_code: z.string().nullable().optional(),
  status: z.string(),
  column_list: z.string(),
  description: z.string().nullable().optional(),
})
export type DatamartRegisterResponse = z.infer<typeof DatamartRegisterResponseSchema>
