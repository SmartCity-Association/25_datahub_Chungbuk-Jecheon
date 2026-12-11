'use client'

import { useSearchParams } from 'next/navigation'

import { ChatContainer } from '@/chat/components/chat-container'
import { ChatErrorMessage } from '@/chat/components/chat-error-message'
import { ChatStreamingProvider } from 'chat-sdk/providers/chat-streaming-provider'
import { ErrorCode } from '@/shared/errors'
import { ErrorBoundary } from '@/shared/ui/common/error-boundary'

import { useChatConversation } from './use-chat-conversation'

/**
 * @remarks
 * 1. Chat Metadata, Message List (InfinitScroll), ChatHistory
 * 2. Passing Streaming Provider to ChatContainer
 *
 * @param props.conversationId - 현재 대화의 고유 식별자
 * @returns Conversation UI
 */
function ChatConversationInner({ conversationId }: { conversationId: string }) {
  const searchParams = useSearchParams()

  const {
    conversation,
    chatHistory,
    initialQuery,
    isMessageLoading,
    hasNextPage,
    isFetchingNextPage,
    fetchNextPage,
    isConversationError,
    isMessageError,
  } = useChatConversation(conversationId, searchParams)

  if (isConversationError || isMessageError) {
    return (
      <ChatErrorMessage
        conversationId={conversationId}
        errorCode={ErrorCode.CHAT_CONVERSATION_LOAD_FAILED}
      />
    )
  }

  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <ChatStreamingProvider
        conversation={conversation as any}
        chatHistory={chatHistory}
        initialQuery={initialQuery ?? undefined}
      >
        <ChatContainer
          isMessageLoading={isMessageLoading}
          onTopReached={() => {
            if (hasNextPage && !isFetchingNextPage) {
              fetchNextPage()
            }
          }}
          hasNextPage={hasNextPage}
          isFetchingNextPage={isFetchingNextPage}
        />
      </ChatStreamingProvider>
    </div>
  )
}

/**
 * `/chat/[ConversationId]` 라우트의 진입점 컴포넌트
 * @returns ConversationUI Component covered ErrorBoundary
 */
export default function ChatConversationClient({ conversationId }: { conversationId: string }) {
  return (
    <ErrorBoundary
      key={conversationId}
      fallback={
        <div className="flex flex-1 flex-col items-center justify-center gap-3">
          <p className="text-faint-foreground text-sm">예상치 못한 오류가 발생했습니다.</p>
        </div>
      }
    >
      <ChatConversationInner conversationId={conversationId} />
    </ErrorBoundary>
  )
}
