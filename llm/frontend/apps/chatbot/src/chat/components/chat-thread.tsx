import type { ChatInputThread, ChatResponseThread } from 'chat-sdk/hooks/use-chat-thread-reducer'
import { useAutoScroll } from '@/chat/providers/auto-scroll-provider'
import { useChatStreaming } from 'chat-sdk/providers/chat-streaming-provider'
import type { FollowUpQuestions, Message } from 'chat-sdk/types/chat'
import { Role } from 'chat-sdk/types/message'
import type { SourceInfo } from 'chat-sdk/types/rag'

import { ChatMessageBubble } from './chat-message-bubble'
import { ChatThreadActionType } from 'chat-sdk/enums/chat-streaming-enum'

type ChatThreadProps = {
  surfacedReqId?: string
}

export function ChatThread({ surfacedReqId }: ChatThreadProps) {
  const { threads, isStreaming, isDraining, displayedText, requestChatStreaming, dispatchThreads } =
    useChatStreaming()
  const { switchAutoScroll, scrollToBottomEnd } = useAutoScroll()

  const handleFollowUpClick = (query: string) => {
    switchAutoScroll(true)
    requestChatStreaming({ query })
    requestAnimationFrame(() => {
      scrollToBottomEnd({ behavior: 'instant' })
    })
  }

  // 이력 버블 인라인 버튼 클릭. 지금은 제출 동작이 같지만, 추적/정책 분기를 위해 분리한다.
  const handleButtonClick = (query: string) => {
    handleFollowUpClick(query)
  }

  const handleRegenerateClick = () => {
    const lastResponse = [...threads].reverse().find((t) => t.type === 'response') as
      | ChatResponseThread
      | undefined
    if (!lastResponse) return

    const lastInput = [...threads]
      .reverse()
      .find((t) => t.type === 'input' && t.req_id === lastResponse.req_id) as
      | ChatInputThread
      | undefined
    const query = lastInput?.query
    if (!query) return

    const responseThreads = threads.filter((t) => t.type === 'response') as ChatResponseThread[]
    const previousResponse = responseThreads[responseThreads.length - 2]

    if (previousResponse) {
      dispatchThreads({ type: 'truncate_after', data: { req_id: previousResponse.req_id } })
    } else {
      dispatchThreads({ type: 'reset', data: {} })
    }

    switchAutoScroll(true)
    requestChatStreaming({ query })
    requestAnimationFrame(() => {
      scrollToBottomEnd({ behavior: 'instant' })
    })
  }

  return (
    <div className="mx-auto flex w-full flex-col gap-8 px-7 py-8 sm:py-10">
      {threads.map((thread, i) => {
        const isLast = i === threads.length - 1

        if (thread.type === ChatThreadActionType.Input) {
          const message: Message = {
            id: thread.req_id ? `${thread.req_id}-${Role.User}` : `${Role.User}-${i}`,
            content: thread.query,
            attachedFiles: thread.files,
            role: Role.User,
            messagePrimaryId: thread.messagePrimaryId ?? '',
          }
          return (
            <ChatMessageBubble
              key={message.id}
              role={Role.User}
              message={message}
              like={0}
              metadata={[]}
              reqId={thread.req_id}
            />
          )
        }

        const richContent = thread.events
          .filter((e) => e.type === ChatThreadActionType.RichResponse && e.data.rich_response)
          .map((e) => ({
            ...e.data.rich_response,
            fallback_text: e.data.rich_response.fallback_text,
          }))
          .filter(Boolean)[0]

        const content =
          (isStreaming || isDraining) && isLast && !thread.is_cancelled
            ? displayedText
            : thread.events
                .filter((e) => e.type === 'message')
                .map((e) => e.data.text)
                .join('')

        const sources: SourceInfo[] = thread.events
          .filter((e) => e.type === ChatThreadActionType.Sources)
          .flatMap((e) => (e.data.sources ?? []) as SourceInfo[])

        const followUpQuestions: FollowUpQuestions[] = thread.events
          .filter((e) => e.type === ChatThreadActionType.FollowUpQuestions)
          .flatMap((e) => e.data.content)
          .map((text: string, idx: number) => ({ id: `q-${idx}`, text }))

        const metadata = thread.events
          .filter((e) => e.type === ChatThreadActionType.Metadata)
          .flatMap((e) => e.data.metadata)
          .map((data: any, idx: number) => ({ id: `q-metadata-${idx}`, metadata: { ...data } }))

        const errorEvent = thread.events.find((e) => e.type === ChatThreadActionType.Error)
        const hasError = !!errorEvent

        const message: Message = {
          id: thread.req_id ? `${thread.req_id}-${Role.Assistant}` : `${Role.Assistant}-${i}`,
          messagePrimaryId: thread.messagePrimaryId ?? '',
          streamId: thread.stream_id,
          content,
          role: Role.Assistant,
          isStreaming: isStreaming && isLast && !thread.is_cancelled,
          sources,
          followUpQuestions,
          richContent,
          langfuseTraceId: thread.langfuseTraceId,
        }

        return (
          <ChatMessageBubble
            key={message.id}
            role={Role.Assistant}
            message={message}
            like={thread.like}
            metadata={metadata}
            sources={sources}
            followUpQuestions={followUpQuestions}
            onFollowUpClick={handleFollowUpClick}
            onButtonClick={handleButtonClick}
            hideButtonBlock={surfacedReqId === thread.req_id}
            isTyping={(isStreaming || isDraining) && isLast}
            hasError={hasError}
            errorCode={errorEvent?.data.meta?.error_code}
            streamId={thread.stream_id}
            reqId={thread.req_id}
            onRegenerateClick={handleRegenerateClick}
          />
        )
      })}
    </div>
  )
}
