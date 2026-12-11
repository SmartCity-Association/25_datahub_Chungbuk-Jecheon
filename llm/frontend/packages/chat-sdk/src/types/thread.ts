/* eslint-disable @typescript-eslint/no-explicit-any */
import type { AttachedFile, ChatHistory } from './chat'
import type { ChatSessionFile } from './chat-session'
import type { SourceInfo } from './rag'

export type ChatResponseThreadEvent =
  | { type: 'start'; message_id?: string; tool_call_id?: string; data: Record<string, unknown> }
  | {
      type: 'message'
      message_id?: string
      tool_call_id?: string
      data: { text: string; delta: string }
    }
  | { type: 'sources'; message_id?: string; tool_call_id?: string; data: { sources: SourceInfo[] } }
  | {
      type: 'metadata'
      message_id?: string
      tool_call_id?: string
      data: { metadata: { langfuse_trace_id?: string; stream_id?: string; message_id?: string } }
    }
  | {
      type: 'follow_up_questions'
      message_id?: string
      tool_call_id?: string
      data: { message_id: string; content: string[] }
    }
  | {
      type: 'rich_response'
      message_id?: string
      tool_call_id?: string
      data: { rich_response: unknown }
    }
  | {
      type: 'error'
      message_id?: string
      tool_call_id?: string
      data: { meta: { error_code: string } }
    }
  | { type: 'block'; message_id?: string; tool_call_id?: string; data: { meta: unknown } }
  | { type: string; message_id?: string; tool_call_id?: string; data: any }

export type ChatResponseThread = {
  type: 'response'
  req_id: string
  stream_id?: string
  like: number
  messagePrimaryId?: string
  langfuseTraceId: string
  is_history?: boolean
  is_cancelled?: boolean
  is_blocked?: boolean
  events: ChatResponseThreadEvent[]
}

export type ChatInputThread = {
  type: 'input'
  req_id?: string
  query: string
  files?: AttachedFile[]
  messagePrimaryId?: string
}

export type ChatThread = ChatInputThread | ChatResponseThread

export type ChatThreadState = ChatThread[]

export type ChatThreadAction =
  | { type: 'reset'; data: unknown }
  | { type: 'restore'; data: { chat_history?: ChatHistory } }
  | { type: 'cancel'; data: unknown }
  | { type: 'input'; data: { query: string; files?: ChatSessionFile[]; req_id?: string } }
  | { type: 'start'; data: { req_id: string; stream_id?: string; client_req_id?: string } }
  | { type: 'metadata'; data?: unknown }
  | { type: 'end'; data: unknown }
  | { type: 'like'; data: { req_id: string; like: number } }
  | { type: 'error'; data: { meta: { error_code: string } } }
  | { type: 'clear_thread'; data: { req_id: string } }
  | { type: 'truncate_after'; data: { req_id: string } }
  | { type: string; data?: any }
