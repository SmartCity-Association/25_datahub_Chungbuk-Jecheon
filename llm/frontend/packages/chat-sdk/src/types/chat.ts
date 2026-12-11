import { ChatSessionType } from 'chat-sdk/enums/chat-session-enum'

import { RichResponseButtonBlock, RichResponseCardBlock, RichResponseListBlock } from './message'

import type { SourceInfo } from './rag'
// ─────────────────────────────────────────────
// 프론트엔드 전용 UI 타입
// 서버 응답 타입은 conversation.ts / message.ts 참고
// ─────────────────────────────────────────────

export type AttachedFile = {
  id: string
  name: string
  size?: number
  type?: string
  status: 'uploading' | 'done' | 'error'
}

export type RichResponseBlockContents = {
  type: 'blocks'
  blocks: Array<RichResponseButtonBlock | RichResponseCardBlock | RichResponseListBlock>
}

export type RichContents =
  | { type: 'markdown'; text: string }
  | { type: 'text'; text: string }
  | { type: 'list'; items: { key: string; text: string }[] }
  | { type: 'card'; cards: { title: string; description: string; link?: string }[] }
  | {
      type: 'button'
      text?: string
      buttons: { label: string; url?: string; variant?: 'primary' | 'secondary' }[]
    }

export type FollowUpQuestions = {
  id: string
  text: string
}

export type SourceItem = {
  id: number
  title: string
  page?: number | null
  excerpt?: string | null
  url?: string | null
}

export type SourceChunk = {
  page?: number | null
  excerpt?: string | null
  score?: number
}

export type GroupedSource = {
  documentId: string
  title: string
  url?: string | null
  chunks: SourceChunk[]
}

/** UI 렌더링용 메시지 타입 (서버 응답은 MessageResponse 참고) */
export type Message = {
  id: string
  role: 'user' | 'assistant'
  content: string
  richContent?: RichContents
  primaryMessageId?: string
  sources?: SourceInfo[]
  followUpQuestions?: FollowUpQuestions[]
  attachedFiles?: AttachedFile[]
  isStreaming?: boolean
  createdAt?: Date
  messagePrimaryId: string
  streamId?: string
  langfuseTraceId?: string
}

/** UI 렌더링용 대화 타입 (서버 응답은 ConversationResponse 참고) */
export type Conversation = {
  id: string // conversation_id
  user_id: string
  title: string
  message_count: number
  created_at: Date
  updated_at: Date
  type: ChatSessionType
}

export type ConversationGroup = {
  label: string
  items: Conversation[]
}

export type ChatActivationActive = {
  status: 'active'
}

export type ChatHistoryMessage = {
  messagePrimaryId: string
  message_id?: string
  langfuseTraceId?: string
  event: string
  content: string
  files?: AttachedFile[]
  metadata?: {
    langfuse_trace_id: string
    tool_call_id?: string
    files?: string
    tool_result?: string
  }
}

export type ChatHistoryRequest = {
  req_id: string
  like?: number
  messages: ChatHistoryMessage[]
}

export type ChatHistory = {
  requests: ChatHistoryRequest[]
}

export type ChatActivation = ChatActivationActive

export type StreamingConversation = Pick<Conversation, 'id' | 'title' | 'type'>
