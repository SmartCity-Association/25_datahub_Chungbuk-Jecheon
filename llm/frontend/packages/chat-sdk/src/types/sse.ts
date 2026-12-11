import { ChatThread } from 'chat-sdk/hooks/use-chat-thread-reducer'
import { ChatSessionFile } from 'chat-sdk/types/chat-session'

import { ChatHistory } from './chat'

export type SseEvent = {
  /** SSE `id:` 필드. Last-Event-ID 추적에 사용 */
  id?: string
  event: string
  data: string
}

export type useChatStreamReturn = {
  threads: ChatThread[]
  isStreaming: boolean
  sendMessage: (query: string, files?: ChatSessionFile[]) => Promise<void>
  cancel: () => void
  restore: (chatHistory?: ChatHistory) => void
}

export type ChatStreamRequestBody = {
  session_id: string
  query: string
  files?: { file_id: string; name: string }[]
}

export type SseEventData = {
  req_id: string
  message_id?: string
  tool_call_id?: string
  delta?: string
  content?: string
  message?: string
  error_code?: string
  files?: unknown[]
}
