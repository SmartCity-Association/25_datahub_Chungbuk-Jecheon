import { useEffect, useRef, type ConsumerProps, type PropsWithChildren } from 'react'

import { useChatThreadReducer } from 'chat-sdk/hooks/use-chat-thread-reducer'
import { useStreamingActions } from 'chat-sdk/hooks/use-streaming-action'
import { useTypingQueue } from 'chat-sdk/hooks/use-typing-queue'
import type { Conversation } from 'chat-sdk/types/chat'
import { requestIdleCallbackSafe } from 'chat-sdk/utils/schedule-util'

import {
  ChatStreamingContext,
  type ChatStreamingInput,
  type ChatStreamingMessage,
  type ChatStreamingContextValue,
} from './chat-streaming-context'

export type { ChatStreamingInput, ChatStreamingMessage, ChatStreamingContextValue }
export { useChatStreaming } from './chat-streaming-context'

export const ChatStreamingConsumer = (props: ConsumerProps<ChatStreamingContextValue>) => (
  <ChatStreamingContext.Consumer {...props} />
)

export const ChatStreamingProvider = ({
  children,
  conversation,
  chatHistory,
  initialQuery,
  onInit,
  onInput,
  onMessage,
  onConversationCreated,
}: PropsWithChildren<{
  conversation: Conversation | null
  chatHistory: any | null
  initialQuery?: string
  onInit?: () => void
  onInput?: (input: ChatStreamingInput) => void
  onMessage?: (message: ChatStreamingMessage) => void
  onConversationCreated?: (conversationId: string) => void
}>) => {
  const [threads, dispatchThreads] = useChatThreadReducer()
  const { displayedText, isDraining, push, start, done, reset: resetQueue } = useTypingQueue(1, 20)
  const initialQueryProcessedRef = useRef<string | null>(null)

  const {
    isStreaming,
    resolvedConversationIdRef,
    streamingActiveRef,
    abortStream,
    requestChatStreaming,
    abortChatStreaming,
    resumeChatStreaming,
  } = useStreamingActions({
    conversation,
    dispatchThreads,
    push,
    start,
    done,
    resetQueue,
    onInput,
    onMessage,
    onConversationCreated,
  })

  useEffect(() => {
    if (!conversation) {
      resolvedConversationIdRef.current = null
      dispatchThreads({ type: 'reset' })
      return
    }

    const { id } = conversation
    const isSameConversation = id === resolvedConversationIdRef.current

    if (streamingActiveRef.current && isSameConversation) return

    if (!isSameConversation) {
      resolvedConversationIdRef.current = id || null
      abortStream()
      resetQueue()
      dispatchThreads({ type: 'reset' })
    }

    if (chatHistory) {
      dispatchThreads({ type: 'restore', data: { chat_history: chatHistory } })
    } else if (
      !isSameConversation &&
      initialQuery &&
      initialQueryProcessedRef.current !== initialQuery
    ) {
      initialQueryProcessedRef.current = initialQuery
      requestChatStreaming({ query: initialQuery })
    }

    if (!isSameConversation) {
      requestIdleCallbackSafe(() => onInit?.())
    }
  }, [
    conversation,
    chatHistory,
    initialQuery,
    requestChatStreaming,
    dispatchThreads,
    onInit,
    resetQueue,
    abortStream,
    resolvedConversationIdRef,
    streamingActiveRef,
  ])

  return (
    <ChatStreamingContext.Provider
      value={{
        conversation,
        isStreaming,
        isDraining,
        threads,
        dispatchThreads,
        displayedText,
        requestChatStreaming,
        abortChatStreaming,
        resumeChatStreaming,
      }}
    >
      {children}
    </ChatStreamingContext.Provider>
  )
}
