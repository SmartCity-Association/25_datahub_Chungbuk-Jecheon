'use client'

import type { PropsWithChildren } from 'react'

import { useChatReadiness } from 'chat-sdk/hooks/use-chat-readiness'

import { ChatReadinessContext } from './chat-readiness-context'

export function ChatReadinessProvider({ children }: PropsWithChildren) {
  const readiness = useChatReadiness()

  const viewStatus = readiness.isInitialLoading
    ? 'loading'
    : readiness.hasNetworkError
      ? 'network_error'
      : (readiness.status ?? 'unknown')

  return (
    <ChatReadinessContext.Provider
      value={{
        data: readiness.data,
        status: readiness.status,
        viewStatus,
        isReady: readiness.isReady,
        isFetching: readiness.isFetching,
        refetch: async () => {
          await readiness.refetch()
        },
      }}
    >
      {children}
    </ChatReadinessContext.Provider>
  )
}

export { useChatReadinessContext } from './chat-readiness-context'
