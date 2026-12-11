export type ChatSessionFile = {
  file_id: string
  name: string
  size?: number
  file_type?: string | null
}

export type ChatSessionFilesRequestBody = {
  files: ChatSessionFile[]
}
