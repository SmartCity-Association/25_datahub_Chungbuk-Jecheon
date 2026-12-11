import { createContext, useContext, type Dispatch } from 'react'

import type { ChatThread, ChatThreadAction } from 'chat-sdk/hooks/use-chat-thread-reducer'
import type { StreamingConversation } from 'chat-sdk/types/chat'

export type AttachedFile = {
  file_id: string
  name: string
  size?: number
  file_type?: string | null
}

export type ChatStreamingInput = {
  conversationId: string
  query: string
  files?: AttachedFile[]
}

export type ChatStreamingMessage = {
  conversationId: string
  type: string
  data: any
}

export type ChatStreamingContextValue = {
  conversation: StreamingConversation | null
  isStreaming: boolean
  isDraining: boolean
  threads: ChatThread[]
  dispatchThreads: Dispatch<ChatThreadAction>
  displayedText: string
  requestChatStreaming: (input: Pick<ChatStreamingInput, 'query' | 'files'>) => void
  abortChatStreaming: (reason: 'manual' | 'auto') => void
  resumeChatStreaming: (streamId: string, reqId: string) => Promise<void>
}

export const ChatStreamingContext = createContext<ChatStreamingContextValue>({
  conversation: null,
  isStreaming: false,
  isDraining: false,
  threads: [],
  dispatchThreads: () => {},
  displayedText: '',
  requestChatStreaming: () => {},
  abortChatStreaming: () => {},
  resumeChatStreaming: async () => {},
})

export const useChatStreaming = () => useContext(ChatStreamingContext)
