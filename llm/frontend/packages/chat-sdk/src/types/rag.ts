/** 내보내기 형식 */
export enum ExportFormat {
  Text = 'text',
  Pdf = 'pdf',
}

/** RAG 검색 결과 출처 */
export interface SourceInfo {
  /** @default "" */
  document_id?: string
  /** @default "" */
  document_title?: string
  page_number?: number | null
  /** @default "" */
  chunk_content?: string
  highlighted_content?: string | null
  /** @default 0 */
  similarity_score?: number
  source_url?: string | null
}

/** RAG 질의 요청 */
export interface QueryRequest {
  /**
   * @minLength 1
   * @maxLength 5000
   */
  question: string
  session_id?: string | null
  /**
   * @min 1
   * @max 20
   * @default 5
   */
  top_k?: number
  /** @default true */
  stream?: boolean
  filters?: Record<string, unknown> | null
}
