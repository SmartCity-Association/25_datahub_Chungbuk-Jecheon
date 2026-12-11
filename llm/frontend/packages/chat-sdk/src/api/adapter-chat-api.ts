import { apiClient } from 'chat-sdk/http/client'
import type {
  ConversationCreate,
  ConversationListResponse,
  ConversationResponse,
  ConversationUpdate,
} from 'chat-sdk/types/conversation'
import type {
  ConversationFileListResponse,
  FileUploadResponse,
  JobStatusResponse,
} from 'chat-sdk/types/document'
import type { FeedbackCreate, FeedbackListResponse, FeedbackResponse } from 'chat-sdk/types/feedback'
import type { MessageCreate, MessageListResponse, MessageResponse } from 'chat-sdk/types/message'
import type { ExportFormat } from 'chat-sdk/types/rag'

import type { ChatApiInterface } from './interface-chat-api'

export class ChatApiAdapter implements ChatApiInterface {
  // ── Conversations ────────────────────────────────────────────

  async listConversations(params?: {
    page?: number
    size?: number
  }): Promise<ConversationListResponse> {
    const { data } = await apiClient.get('/conversations', { params })
    return data
  }

  async createConversation(body: ConversationCreate): Promise<ConversationResponse> {
    const { data } = await apiClient.post('/conversations', body)
    return data
  }

  async getConversation(conversationId: string): Promise<ConversationResponse> {
    const { data } = await apiClient.get(`/conversations/${conversationId}`)
    return data
  }

  async updateConversation(
    conversationId: string,
    body: ConversationUpdate
  ): Promise<ConversationResponse> {
    const { data } = await apiClient.put(`/conversations/${conversationId}`, body)
    return data
  }

  async deleteConversation(conversationId: string): Promise<void> {
    await apiClient.delete(`/conversations/${conversationId}`)
  }

  // ── Messages ─────────────────────────────────────────────────

  async listMessages(
    conversationId: string,
    params?: { page?: number; size?: number }
  ): Promise<MessageListResponse> {
    const { data } = await apiClient.get(`/messages/${conversationId}`, { params })
    return data
  }

  async sendMessage(conversationId: string, body: MessageCreate): Promise<MessageResponse> {
    const { data } = await apiClient.post(`/messages/${conversationId}`, body)
    return data
  }

  async resumeStream(conversationId: string, streamId: string): Promise<unknown> {
    const { data } = await apiClient.get(`/messages/${conversationId}/stream/${streamId}`)
    return data
  }

  // ── Feedback ─────────────────────────────────────────────────

  async createFeedback(body: FeedbackCreate): Promise<FeedbackResponse> {
    const { data } = await apiClient.post('/feedback', body)
    return data
  }

  async listFeedback(
    conversationId: string,
    params?: { page?: number; size?: number }
  ): Promise<FeedbackListResponse> {
    const { data } = await apiClient.get(`/feedback/${conversationId}`, { params })
    return data
  }

  // ── Export ───────────────────────────────────────────────────

  async exportConversation(conversationId: string, format?: ExportFormat): Promise<Blob> {
    const { data } = await apiClient.get(`/export/${conversationId}`, {
      params: { format },
      responseType: 'blob',
    })
    return data
  }

  // ── Files ─────────────────────────────────────────────────────
  async listConversationFiles(conversationId: string): Promise<ConversationFileListResponse> {
    const { data } = await apiClient.get(`/conversations/${conversationId}/files`)
    return data
  }
  async deleteUploadFiles(conversationId: string, documentId: string): Promise<void> {
    const { data } = await apiClient.delete(`/conversations/${conversationId}/files/${documentId}`)
    return data
  }
  async uploadFiles(
    conversationId: string,
    files: File[],
    onProgress?: (status: JobStatusResponse) => void
  ): Promise<FileUploadResponse> {
    const formData = new FormData()
    files.forEach((file) => formData.append('files', file))

    const { data } = await apiClient.post(`/conversations/${conversationId}/files`, formData)

    let isCompleted = false
    while (!isCompleted) {
      await new Promise((resolve) => setTimeout(resolve, 2000))
      const jobStatus = await this.getFileJobStatus(conversationId, data.job_id)

      if (onProgress) {
        onProgress(jobStatus)
      }

      if (jobStatus.status === 'completed' && jobStatus.result !== null) {
        isCompleted = true
      } else if (jobStatus.status === 'failed') {
        throw new Error(jobStatus.error || 'File upload failed')
      }
    }

    return data
  }

  async getFileJobStatus(conversationId: string, jobId: string): Promise<JobStatusResponse> {
    const { data } = await apiClient.get(`/conversations/${conversationId}/files/jobs/${jobId}`)
    return data
  }

  async downloadDocument(documentId: string) {
    const { data } = await apiClient.get(`/documents/${documentId}/download`, {
      responseType: 'blob',
    })
    return data
  }
}
