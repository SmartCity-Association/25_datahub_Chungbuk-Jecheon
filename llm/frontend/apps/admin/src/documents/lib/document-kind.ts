/**
 * 문서 유형(RAG / NL2SQL / 데이터마트) 판별과 화면 표시 정책.
 *
 * 판별 기준이 `data_source_type` 값 비교뿐이라 컴포넌트마다 리터럴을 두고 싶어지지만,
 * 기준이 바뀌면 화면 다섯 군데를 같이 고쳐야 한다. 판별은 이 모듈에서만 한다.
 */

export type DocumentKind = 'rag' | 'nl2sql' | 'datamart'

/** 파일을 올려 등록하는 유형. 데이터마트는 파일 없이 테이블 이름으로 등록한다. */
export type FileDocumentKind = Exclude<DocumentKind, 'datamart'>

/** 등록 다이얼로그에서 파일 업로드 갈래를 탈지 판정한다. */
export function isFileDocumentKind(kind: DocumentKind): kind is FileDocumentKind {
  return kind !== 'datamart'
}

/** 목록 행(DocumentListItem)과 상세(DocumentDetail) 양쪽을 받도록 최소 형태만 요구한다. */
export type DocumentKindSource = { data_source_type?: string | null }

/**
 * 문서 유형을 판정한다.
 * `data_source_type` 은 RAG 쪽에서 자유값(`public_file` 등)이거나 비어 있을 수 있고,
 * `'nl2sql'`·`'datamart'` 는 백엔드가 예약어로 막아둔 값이라 두 값 비교로 충분하다
 * (계약 §1, admin-api `document_types.py` 의 RESERVED_DATA_SOURCE_TYPES).
 */
export function getDocumentKind(doc: DocumentKindSource | null | undefined): DocumentKind {
  switch (doc?.data_source_type) {
    case 'nl2sql':
      return 'nl2sql'
    case 'datamart':
      return 'datamart'
    default:
      return 'rag'
  }
}

export type DocumentViewPolicy = {
  /** 청크 수 표시 여부. NL2SQL 은 청킹을 타지 않아 항상 0 이다. */
  showChunkCount: boolean
  /** 상세의 청크 목록 패널 표시 여부. */
  showChunksPanel: boolean
  /** 데이터셋 전용 입력란(파일설명·컬럼설명) 표시 여부. */
  showDatasetFields: boolean
  /** 데이터셋 입력란 라벨. 데이터마트는 파일이 없어 "파일설명" 대신 "테이블 정보" 를 쓴다. */
  datasetFieldLabels: { description: string; columnList: string }
  /**
   * 데이터셋 입력란의 글자 수 표시 여부. 데이터마트는 표시하지 않는다(2026-11-11 고은님 요청).
   * 서버 상한(설명 2000자·컬럼 5000자)을 넘기면 저장 시 422 가 난다.
   */
  showDatasetCharCount: boolean
  /** 원본 다운로드 버튼 표시 여부. 데이터마트는 원본 파일이 없어 서버가 항상 409 를 돌려준다. */
  showDownload: boolean
  /** 영구 삭제 확인 문구. 데이터마트는 등록만 지우고 외부 테이블은 남긴다(_physical_delete_datamart). */
  physicalDeleteNotice: string
  /** 유형 칩 강조 여부. 일반문서는 회색, 정형 데이터(NL2SQL·데이터마트)는 브랜드색이다. */
  highlightKindChip: boolean
  /**
   * 상세 메타에 `source_path` 를 보일 때의 라벨. null 이면 감춘다.
   * 파일 유형의 source_path 는 서버 임시 경로라 관리자에게 의미가 없고,
   * 데이터마트는 `datamart://<DB>/<테이블>` 이라 어느 테이블인지 알려 준다.
   * 상세 응답에는 table_name 필드가 없어(admin-api DocumentSummary) 이 값으로 대신한다.
   */
  sourcePathLabel: string | null
  /** 공개범위 저장 안내 문구. NL2SQL 은 Qdrant 동기화가 없어 "검색 인덱스" 문구가 거짓이 된다. */
  accessScopeHint: string
  /** 목록·상세에서 쓰는 유형 라벨. */
  kindLabel: string
}

const FILE_PHYSICAL_DELETE_NOTICE =
  '데이터베이스 및 스토리지에서 완전히 삭제되며 어떠한 방법으로도 복구할 수 없습니다.'

const FILE_DATASET_LABELS = { description: '파일설명', columnList: '컬럼설명' }

const POLICIES: Record<DocumentKind, DocumentViewPolicy> = {
  rag: {
    showChunkCount: true,
    showChunksPanel: true,
    showDatasetFields: false,
    datasetFieldLabels: FILE_DATASET_LABELS,
    showDatasetCharCount: true,
    showDownload: true,
    physicalDeleteNotice: FILE_PHYSICAL_DELETE_NOTICE,
    highlightKindChip: false,
    sourcePathLabel: null,
    accessScopeHint: '저장 버튼을 누르면 반영되며 검색 인덱스까지 함께 갱신된다',
    kindLabel: '일반문서',
  },
  nl2sql: {
    showChunkCount: false,
    showChunksPanel: false,
    showDatasetFields: true,
    datasetFieldLabels: FILE_DATASET_LABELS,
    showDatasetCharCount: true,
    showDownload: true,
    physicalDeleteNotice: FILE_PHYSICAL_DELETE_NOTICE,
    highlightKindChip: true,
    sourcePathLabel: null,
    accessScopeHint: '저장 버튼을 누르면 반영된다',
    kindLabel: 'NL2SQL',
  },
  // 청킹·Qdrant 색인이 없는 점은 NL2SQL 과 같다(is_vectorless). 다른 점은 원본 파일이 없다는 것이다.
  datamart: {
    showChunkCount: false,
    showChunksPanel: false,
    // 상세 구성은 NL2SQL 과 같고, 라벨과 글자 수 표시만 다르다.
    showDatasetFields: true,
    datasetFieldLabels: { description: '테이블 정보', columnList: '컬럼 정보' },
    showDatasetCharCount: false,
    showDownload: false,
    physicalDeleteNotice:
      '문서관리 등록만 삭제됩니다. 데이터마트의 테이블과 데이터는 그대로 남으며, 같은 테이블을 다시 등록할 수 있습니다.',
    highlightKindChip: true,
    sourcePathLabel: '데이터마트 테이블',
    accessScopeHint: '저장 버튼을 누르면 반영된다',
    kindLabel: '데이터마트',
  },
}

/** 유형별 화면 표시 정책. */
export function documentViewPolicy(kind: DocumentKind): DocumentViewPolicy {
  return POLICIES[kind]
}
