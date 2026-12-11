import { createContext, useContext } from 'react'

import type {
  ChatReadinessResponse,
  ChatReadinessStatus,
  ChatReadinessViewStatus,
} from 'chat-sdk/types/readiness'

export type ChatReadinessContextValue = {
  data: ChatReadinessResponse | undefined
  status: ChatReadinessStatus | undefined
  viewStatus: ChatReadinessViewStatus
  isReady: boolean
  isFetching: boolean
  refetch: () => Promise<unknown>
}

export const ChatReadinessContext = createContext<ChatReadinessContextValue | null>(null)

export function useChatReadinessContext(): ChatReadinessContextValue {
  const context = useContext(ChatReadinessContext)

  if (!context) {
    throw new Error('useChatReadinessContext must be used within ChatReadinessProvider')
  }

  return context
}
