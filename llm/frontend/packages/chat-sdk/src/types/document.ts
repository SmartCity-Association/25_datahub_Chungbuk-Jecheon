export type UploadJobStatus =
  | 'idle'
  | 'uploading'
  | 'queued'
  | 'processing'
  | 'completed'
  | 'failed'

export type FileUploadResponse = {
  job_id: string
  conversation_id: string
  status: 'queued'
  total_files: number
}

export type JobStatusResponse = {
  job_id: string
  conversation_id: string
  status: 'queued' | 'processing' | 'completed' | 'failed'
  progress: number | null
  message: string | null
  result: Record<string, unknown> | null
  error: string | null
}

export type ConversationFileItem = {
  document_id: string
  filename: string
  status: string | null
}

export type ConversationFileListResponse = {
  files: ConversationFileItem[]
  total: number
}
