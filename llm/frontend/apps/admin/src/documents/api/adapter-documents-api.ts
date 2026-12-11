import { apiClient } from '@/infrastructure/http/client'

import { DocumentsApi } from './interface-documents-api'
import {
  DocumentListSchema,
  DocumentDetailSchema,
  DocumentChunkListSchema,
  DocumentVersionListSchema,
  UploadResultSchema,
  DownloadUrlSchema,
  DocumentStatsSchema,
  DocumentListResponse,
  DocumentDetail,
  DocumentChunkListResponse,
  DocumentVersionListResponse,
  UploadResultResponse,
  DownloadUrlResponse,
  DocumentStatsResponse,
  DocumentActionResponseSchema,
  DocumentActionResponse,
  DocumentUpdatePayload,
  DocumentAccessScopeUpdate,
  DocumentAccessScopeUpdateSchema,
  JobStatusSchema,
  JobStatus,
  DatamartValidateResponseSchema,
  DatamartValidateResponse,
  DatamartRegisterSchema,
  DatamartRegisterPayload,
  DatamartRegisterResponseSchema,
  DatamartRegisterResponse,
} from '../types'

function formatActionFailure(action: DocumentActionResponse): string {
  const metadata = action.metadata
  const rustfsDelete = metadata?.rustfs_delete
  if (rustfsDelete && typeof rustfsDelete === 'object' && 'error' in rustfsDelete) {
    return String((rustfsDelete as { error?: unknown }).error || 'RustFS object delete failed')
  }
  const qdrantDelete = metadata?.qdrant_delete
  if (qdrantDelete && typeof qdrantDelete === 'object' && 'error' in qdrantDelete) {
    return String((qdrantDelete as { error?: unknown }).error || 'Qdrant point delete failed')
  }
  return `${action.action_type} failed`
}

function parseDocumentActionResponse(data: unknown): DocumentActionResponse {
  const action = DocumentActionResponseSchema.parse(data)
  if (action.status === 'failed') {
    throw new Error(formatActionFailure(action))
  }
  return action
}

export class DocumentsApiAdapter implements DocumentsApi {
  async listDocuments(params?: Record<string, any>): Promise<DocumentListResponse> {
    const res = await apiClient.get('/documents', { params })
    return DocumentListSchema.parse(res.data)
  }

  async getDocument(id: string): Promise<DocumentDetail> {
    const res = await apiClient.get(`/documents/${id}`)
    return DocumentDetailSchema.parse(res.data)
  }

  async getDocumentChunks(
    id: string,
    params?: Record<string, any>
  ): Promise<DocumentChunkListResponse> {
    const res = await apiClient.get(`/documents/${id}/chunks`, { params })
    return DocumentChunkListSchema.parse(res.data)
  }

  async getDocumentVersions(id: string): Promise<DocumentVersionListResponse> {
    const res = await apiClient.get(`/documents/${id}/versions`)
    return DocumentVersionListSchema.parse(res.data)
  }

  async uploadDocument(formData: FormData): Promise<UploadResultResponse> {
    const orgCode = formData.get('organization_code') as string | null
    if (orgCode) {
      formData.delete('organization_code')
    }
    // 2. Query Parameter(params)로 추가하여 전송
    const res = await apiClient.post('/documents/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      params: orgCode ? { organization_code: orgCode } : undefined,
    })
    return UploadResultSchema.parse(res.data)
  }

  async getJobStatus(taskId: string): Promise<JobStatus> {
    const res = await apiClient.get(`/documents/jobs/${taskId}`)
    return JobStatusSchema.parse(res.data)
  }

  async getDownloadUrl(id: string): Promise<DownloadUrlResponse> {
    const res = await apiClient.get(`/documents/${id}/download-url`)
    return DownloadUrlSchema.parse(res.data)
  }

  async updateDocument(id: string, payload: DocumentUpdatePayload): Promise<DocumentDetail> {
    const res = await apiClient.patch(`/documents/${id}`, payload)
    return DocumentDetailSchema.parse(res.data)
  }

  async updateDocumentAccessScope(
    id: string,
    accessScope: 'open' | 'close'
  ): Promise<DocumentAccessScopeUpdate> {
    const res = await apiClient.patch(`/documents/${id}/access-scope`, {
      access_scope: accessScope,
    })
    return DocumentAccessScopeUpdateSchema.parse(res.data)
  }

  async getStats(): Promise<DocumentStatsResponse> {
    const res = await apiClient.get('/documents/stats')
    return DocumentStatsSchema.parse(res.data)
  }

  async validateDatamartTable(tableName: string): Promise<DatamartValidateResponse> {
    const res = await apiClient.post('/documents/datamart/validate', { table_name: tableName })
    return DatamartValidateResponseSchema.parse(res.data)
  }

  async registerDatamartTable(payload: DatamartRegisterPayload): Promise<DatamartRegisterResponse> {
    // 서버가 extra="forbid" 라 화면 상태가 섞여 들어가지 않도록 스키마로 한 번 거른다.
    const body = DatamartRegisterSchema.parse(payload)
    const res = await apiClient.post('/documents/datamart', body)
    return DatamartRegisterResponseSchema.parse(res.data)
  }

  async reindexDocument(id: string): Promise<DocumentActionResponse> {
    const res = await apiClient.post(`/documents/${id}/reindex`)
    return parseDocumentActionResponse(res.data)
  }

  async deleteDocument(id: string): Promise<DocumentActionResponse> {
    const res = await apiClient.delete(`/documents/${id}`)
    return parseDocumentActionResponse(res.data)
  }

  async restoreDocument(id: string): Promise<DocumentActionResponse> {
    const res = await apiClient.post(`/documents/${id}/restore`)
    return parseDocumentActionResponse(res.data)
  }

  async reconcileDocument(id: string): Promise<DocumentActionResponse> {
    const res = await apiClient.post(`/documents/${id}/reconcile`)
    return parseDocumentActionResponse(res.data)
  }

  async physicalDeleteDocument(id: string, reason: string): Promise<DocumentActionResponse> {
    const res = await apiClient.delete(`/documents/${id}/physical`, { data: { reason } })
    return parseDocumentActionResponse(res.data)
  }
}
