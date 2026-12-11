export type ChatFileAttachmentStatus = 'uploading' | 'uploaded' | 'failed'

export type ChatFileAttachmentEntry = {
  id: string
  file: File
  documentId?: string
  status: ChatFileAttachmentStatus
}

export type ChatFileAttachmentState = {
  entries: ChatFileAttachmentEntry[]
}

export type ChatFileAttachmentAction =
  | { type: 'files_added'; entries: ChatFileAttachmentEntry[] }
  | { type: 'file_uploaded'; entryId: string; documentId: string }
  | { type: 'file_upload_failed'; entryId: string }
  | { type: 'file_removed'; entryId: string }
  | { type: 'reset' }
