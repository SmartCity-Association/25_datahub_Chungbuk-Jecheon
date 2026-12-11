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

export interface ChatApiInterface {
  // ── Conversations ────────────────────────────────────────────
  /** GET /conversations */
  listConversations(params?: { page?: number; size?: number }): Promise<ConversationListResponse>
  /** POST /conversations */
  createConversation(data: ConversationCreate): Promise<ConversationResponse>
  /** GET /conversations/{conversation_id} */
  getConversation(conversationId: string): Promise<ConversationResponse>
  /** PUT /conversations/{conversation_id} */
  updateConversation(
    conversationId: string,
    data: ConversationUpdate
  ): Promise<ConversationResponse>
  /** DELETE /conversations/{conversation_id} */
  deleteConversation(conversationId: string): Promise<void>

  // ── Messages ─────────────────────────────────────────────────
  /** GET /messages/{conversation_id} */
  listMessages(
    conversationId: string,
    params?: { page?: number; size?: number }
  ): Promise<MessageListResponse>
  /** POST /messages/{conversation_id} */
  sendMessage(conversationId: string, data: MessageCreate): Promise<MessageResponse>
  /** GET /messages/{conversation_id}/stream/{stream_id} — SSE 재연결 */
  resumeStream(conversationId: string, streamId: string): Promise<unknown>

  // ── Feedback ─────────────────────────────────────────────────
  /** POST /feedback */
  createFeedback(data: FeedbackCreate): Promise<FeedbackResponse>
  /** GET /feedback/{conversation_id} */
  listFeedback(
    conversationId: string,
    params?: { page?: number; size?: number }
  ): Promise<FeedbackListResponse>

  // ── Export ───────────────────────────────────────────────────
  /** GET /export/{conversation_id} */
  exportConversation(conversationId: string, format?: ExportFormat): Promise<Blob>

  // ── Files ─────────────────────────────────────────────────────
  listConversationFiles(conversationId: string): Promise<ConversationFileListResponse>
  /** DELETE /conversations/{conversation_id}/files/{document_id} */
  deleteUploadFiles(conversationId: string, documentId: string): Promise<void>
  /** POST /conversations/{conversation_id}/files */
  uploadFiles(
    conversationId: string,
    files: File[],
    onProgress?: (status: JobStatusResponse) => void
  ): Promise<FileUploadResponse>
  /** GET /conversations/{conversation_id}/files/jobs/{job_id} */
  getFileJobStatus(conversationId: string, jobId: string): Promise<JobStatusResponse>

  /** GET /documents/{document_id}/download */
  downloadDocument(documentId: string): Promise<Blob>
}
