import {
  DocumentListResponse,
  DocumentDetail,
  DocumentChunkListResponse,
  DocumentVersionListResponse,
  UploadResultResponse,
  DownloadUrlResponse,
  DocumentStatsResponse,
  DocumentActionResponse,
  DocumentUpdatePayload,
  DocumentAccessScopeUpdate,
  JobStatus,
  DatamartValidateResponse,
  DatamartRegisterPayload,
  DatamartRegisterResponse,
} from '../types'

export interface DocumentsApi {
  listDocuments(params?: Record<string, any>): Promise<DocumentListResponse>
  getDocument(id: string): Promise<DocumentDetail>
  getDocumentChunks(id: string, params?: Record<string, any>): Promise<DocumentChunkListResponse>
  getDocumentVersions(id: string): Promise<DocumentVersionListResponse>
  uploadDocument(formData: FormData): Promise<UploadResultResponse>
  updateDocument(id: string, payload: DocumentUpdatePayload): Promise<DocumentDetail>
  updateDocumentAccessScope(
    id: string,
    accessScope: 'open' | 'close'
  ): Promise<DocumentAccessScopeUpdate>
  getJobStatus(taskId: string): Promise<JobStatus>
  getDownloadUrl(id: string): Promise<DownloadUrlResponse>
  getStats(): Promise<DocumentStatsResponse>

  // Datamart (동기 등록 — 업로드 큐·작업 polling 없음)
  validateDatamartTable(tableName: string): Promise<DatamartValidateResponse>
  registerDatamartTable(payload: DatamartRegisterPayload): Promise<DatamartRegisterResponse>

  // Document Actions
  reindexDocument(id: string): Promise<DocumentActionResponse>
  deleteDocument(id: string): Promise<DocumentActionResponse>
  restoreDocument(id: string): Promise<DocumentActionResponse>
  reconcileDocument(id: string): Promise<DocumentActionResponse>
  physicalDeleteDocument(id: string, reason: string): Promise<DocumentActionResponse>
}
