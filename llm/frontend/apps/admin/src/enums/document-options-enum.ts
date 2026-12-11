import type { DocumentKind } from '@/documents/lib/document-kind'

export const SOURCE_TYPE_OPTIONS = [
  { value: 'public_api', label: '공공 API' },
  { value: 'public_file', label: '공공 파일' },
  { value: 'administrative_data', label: '행정 데이터' },
  { value: 'document', label: '문서' },
  { value: 'local', label: '로컬 파일' },
]

export const SOURCE_TYPE_LABELS: Record<string, string> = Object.fromEntries(
  SOURCE_TYPE_OPTIONS.map(({ value, label }) => [value, label])
)

export const ACCESS_SCOPE_OPTIONS = [
  { value: 'close', label: '비공개' },
  { value: 'open', label: '공개' },
]

export const ACCESS_SCOPE_LABELS: Record<string, string> = Object.fromEntries(
  ACCESS_SCOPE_OPTIONS.map(({ value, label }) => [value, label])
)

/**
 * 어드민 채팅 첨부 허용 확장자. 파서가 PDF·DOCX만 처리하므로 둘만 고르게 한다.
 * 문서 등록 화면은 아래 별도 규칙을 쓴다.
 */
export const DOCUMENT_UPLOAD_ALLOWED_EXTENSIONS = ['pdf', 'docx'] as const

/** file input의 accept 속성값. 허용 확장자와 항상 같이 움직인다. */
export const DOCUMENT_UPLOAD_ACCEPT = DOCUMENT_UPLOAD_ALLOWED_EXTENSIONS.map(
  (extension) => `.${extension}`
).join(',')

/** 파일명이 허용 확장자인지 검사한다. */
export function isAllowedDocumentFile(filename: string): boolean {
  const extension = filename.split('.').pop()?.toLowerCase() ?? ''
  return (DOCUMENT_UPLOAD_ALLOWED_EXTENSIONS as readonly string[]).includes(extension)
}

/**
 * 목록 구분 필터 옵션. 서버 파라미터 이름은 `filter` 이고 값은 rag|nl2sql|datamart 이다(계약 §1.2,
 * PR #171). 서버의 `rag` 는 NL2SQL·데이터마트를 뺀 나머지 전부다.
 * `data_source_type` 파라미터와는 다른 값이니 혼동하지 않는다.
 */
export const DOCUMENT_KIND_FILTER_OPTIONS = [
  { value: 'rag', label: '일반문서' },
  { value: 'nl2sql', label: 'NL2SQL' },
  { value: 'datamart', label: '데이터마트' },
]

/**
 * 문서 등록 다이얼로그 전용 업로드 규칙.
 *
 * 위의 `DOCUMENT_UPLOAD_ALLOWED_EXTENSIONS` 를 넓히지 않고 따로 둔다 —
 * 그 상수는 어드민 채팅 첨부(`chat-admin/components/chat-input-bar.tsx`)가 쓰고 있어서
 * 넓히면 채팅 첨부까지 CSV·XLSX 가 조용히 열린다. 등록 화면만 열려야 한다.
 *
 * 확장자 배열·accept 문자열·유형별 최대 크기가 항상 같이 움직이도록 한 객체에 모은다.
 */
export const DOCUMENT_REGISTER_RULES = {
  rag: { extensions: ['pdf'], accept: '.pdf', maxSizeMb: 30 },
  nl2sql: { extensions: ['csv', 'xlsx'], accept: '.csv,.xlsx', maxSizeMb: 200 },
} as const

export type DocumentRegisterKind = keyof typeof DOCUMENT_REGISTER_RULES

/**
 * 등록 다이얼로그의 유형 버튼. 화면에서 고르는 값이고 서버로는 보내지 않는다.
 * 일반 문서·NL2SQL 은 파일을 올리고(백엔드가 확장자로 라우팅, 계약 §1.3),
 * 데이터마트는 파일 없이 테이블 이름으로 등록한다(PR #171). 갈래 판정은 document-kind 모듈이 한다.
 */
export const DOCUMENT_REGISTER_KIND_OPTIONS: readonly { value: DocumentKind; label: string }[] = [
  { value: 'rag', label: '일반 문서' },
  { value: 'nl2sql', label: 'NL2SQL' },
  { value: 'datamart', label: '데이터마트' },
]

/** 유형별 등록 규칙. */
export function documentRegisterRule(kind: DocumentRegisterKind) {
  return DOCUMENT_REGISTER_RULES[kind]
}

/** 파일명이 해당 유형에서 허용되는 확장자인지 검사한다. 대문자 확장자도 받는다. */
export function isAllowedRegisterFile(filename: string, kind: DocumentRegisterKind): boolean {
  const extension = filename.split('.').pop()?.toLowerCase() ?? ''
  return (DOCUMENT_REGISTER_RULES[kind].extensions as readonly string[]).includes(extension)
}

/**
 * 확장자로 어느 파이프라인을 타는지 되짚는다.
 * 백엔드가 확장자로 라우팅하므로(계약 §1.3) 화면 표시(칩)와 드롭 검증에만 쓴다.
 */
export function registerKindOfFile(filename: string): DocumentRegisterKind | null {
  const extension = filename.split('.').pop()?.toLowerCase() ?? ''
  if ((DOCUMENT_REGISTER_RULES.nl2sql.extensions as readonly string[]).includes(extension)) {
    return 'nl2sql'
  }
  if ((DOCUMENT_REGISTER_RULES.rag.extensions as readonly string[]).includes(extension)) {
    return 'rag'
  }
  return null
}
