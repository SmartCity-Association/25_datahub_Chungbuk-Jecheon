import { CHAT_READINESS_QUERY_KEY } from 'chat-sdk/constants/readiness-config'
import type { ChatReadinessResponse } from 'chat-sdk/types/readiness'

import type { QueryClient } from '@tanstack/react-query'

export function markChatModelNotReady(queryClient: QueryClient): void {
  const fallback: ChatReadinessResponse = {
    status: 'unknown',
    message: 'chat model is not ready',
  }

  queryClient.setQueryData(CHAT_READINESS_QUERY_KEY, fallback)
  void queryClient.invalidateQueries({ queryKey: CHAT_READINESS_QUERY_KEY })
}
