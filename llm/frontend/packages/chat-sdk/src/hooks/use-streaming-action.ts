import { useCallback, useRef, useState } from 'react'

import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import type { ChatThreadAction } from 'chat-sdk/hooks/use-chat-thread-reducer'
import { markChatModelNotReady } from 'chat-sdk/lib/readiness-query'
import { createSseEventProcessor } from 'chat-sdk/lib/sse-processor'
import { readSseStream, fetchAndReadResumeStream } from 'chat-sdk/lib/sse-reader'
import type {
  ChatStreamingInput,
  ChatStreamingMessage,
} from 'chat-sdk/providers/chat-streaming-context'
import { chatPaths } from 'chat-sdk/config/chat-paths'
import { getChatSdkConfig } from 'chat-sdk/config/chat-sdk-config'
import { ErrorCode } from 'chat-sdk/errors/error-code'
import { chatService } from 'chat-sdk/services'
import type { StreamingConversation } from 'chat-sdk/types/chat'
import { logger } from 'chat-sdk/logging'
import { requestAnimationFrameSafe } from 'chat-sdk/utils/schedule-util'

import { STREAMING_TIMEOUT_MS } from '../enums/chat-streaming-enum'

type UseStreamingActionsOpts = {
  conversation: StreamingConversation | null
  dispatchThreads: (action: ChatThreadAction) => void
  push: (text: string) => void
  start: () => void
  done: () => void
  resetQueue: () => void
  onInput?: (input: ChatStreamingInput) => void
  onMessage?: (message: ChatStreamingMessage) => void
  onConversationCreated?: (conversationId: string) => void
}

export function useStreamingActions({
  conversation,
  dispatchThreads,
  push,
  start,
  done,
  resetQueue,
  onInput,
  onMessage,
  onConversationCreated,
}: UseStreamingActionsOpts) {
  const [isStreaming, setIsStreaming] = useState(false)

  const abortControllerRef = useRef<AbortController | null>(null)
  const resolvedConversationIdRef = useRef<string | null>(null)
  const streamingActiveRef = useRef(false)
  const lastEventIdRef = useRef<string | null>(null)
  const streamIdRef = useRef<string | null>(null)
  const richResponseReceivedRef = useRef(false)
  const timeoutIdRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const queryClient = useQueryClient()

  // useEffect에서 conversation 변경 시 사용 (cancel dispatch 없이 순수 abort)
  const abortStream = useCallback(() => {
    abortControllerRef.current?.abort()
    abortControllerRef.current = null
    streamingActiveRef.current = false
    setIsStreaming(false)
  }, [])

  const requestChatStreaming = useCallback(
    async ({ query, files }: Pick<ChatStreamingInput, 'query' | 'files'>) => {
      if (!conversation) return

      let conversationId = resolvedConversationIdRef.current ?? conversation.id

      if (!conversationId) {
        try {
          const newConv = await chatService.createConversation({
            title: query,
            session_type: conversation?.type,
          })
          conversationId = newConv.id
          resolvedConversationIdRef.current = conversationId
          onConversationCreated?.(conversationId)
        } catch {
          getChatSdkConfig().showErrorToast(ErrorCode.CHAT_CONVERSATION_START_FAILED)
          return
        }
      }

      abortControllerRef.current?.abort()
      const controller = new AbortController()
      abortControllerRef.current = controller
      streamingActiveRef.current = true

      const clientReqId = Math.random().toString(36).substring(7)

      resetQueue()
      setIsStreaming(true)
      dispatchThreads({ type: 'input', data: { query, files, req_id: clientReqId } })
      lastEventIdRef.current = null
      streamIdRef.current = null
      richResponseReceivedRef.current = false

      if (onInput) {
        requestAnimationFrameSafe(() => onInput({ conversationId, query, files }))
      }

      let currentRunId: string | null = null

      const resetTimeout = () => {
        if (timeoutIdRef.current) clearTimeout(timeoutIdRef.current)
        timeoutIdRef.current = setTimeout(() => {
          logger.warn('chat_stream_timeout', { timeoutMs: STREAMING_TIMEOUT_MS })

          // Start 이벤트를 아직 받지 못한 경우, 에러를 매칭할 response 쓰레드가 없어
          // 아래 error dispatch가 소실되므로 client_req_id 기준으로 response 쓰레드를 먼저 생성한다.
          if (!currentRunId) {
            dispatchThreads({
              type: 'start',
              data: { req_id: clientReqId, client_req_id: clientReqId },
            })
          }

          dispatchThreads({
            type: 'error',
            data: {
              req_id: currentRunId ?? clientReqId,
              error_code: ErrorCode.CHAT_STREAM_FAILED,
            },
          })
          controller.abort()
        }, STREAMING_TIMEOUT_MS)
      }

      try {
        const response = await fetch(chatPaths.stream(), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ conversationId, query, files }),
          signal: controller.signal,
        })

        if (!response.ok || !response.body) {
          const errorData = await response.json().catch(() => ({}))
          const isModelNotReady =
            response.status === 503 && errorData.error_code === ErrorCode.CHAT_MODEL_NOT_READY

          if (isModelNotReady) {
            markChatModelNotReady(queryClient)
          }

          dispatchThreads({ type: 'start', data: { req_id: clientReqId } })
          dispatchThreads({
            type: 'error',
            data: {
              req_id: clientReqId,
              error_code:
                typeof errorData.error_code === 'string'
                  ? errorData.error_code
                  : ErrorCode.CHAT_STREAM_FAILED,
            },
          })

          if (isModelNotReady) return
          throw new Error(errorData.error || 'Streaming request failed')
        }

        const reader = response.body.getReader()
        const decoder = new TextDecoder()
        resetTimeout()

        const processEvents = createSseEventProcessor({
          getReqId: () => currentRunId,
          dispatchThreads,
          push,
          done: () => {
            done()
            controller.abort()
          },
          onStreamEvent: ({ run_id, stream_id }) => {
            currentRunId = run_id
            streamIdRef.current = stream_id
            start()
            dispatchThreads({
              type: 'start',
              data: { req_id: run_id, stream_id, client_req_id: clientReqId },
            })
            setIsStreaming(true)
          },
          onEachEvent: resetTimeout,
          onMessage,
          conversationId,
          richResponseReceivedRef,
          lastEventIdRef,
        })

        await readSseStream(reader, decoder, processEvents)

        if (!richResponseReceivedRef.current && streamIdRef.current && !controller.signal.aborted) {
          logger.debug('chat_stream_auto_resume_started')
          await fetchAndReadResumeStream({
            url: chatPaths.messageStream(conversationId, streamIdRef.current!),
            signal: controller.signal,
            reqId: currentRunId ?? clientReqId,
            processEvents,
            dispatchThreads,
            lastEventId: lastEventIdRef.current,
          })
          logger.debug('chat_stream_auto_resume_completed')
        }
      } catch (error: any) {
        if (error.name === 'AbortError') return
        if (currentRunId) {
          dispatchThreads({
            type: 'error',
            data: { req_id: '', error_code: ErrorCode.CHAT_STREAM_FAILED },
          })
        }
        logger.error('chat_stream_failed')
        getChatSdkConfig().showErrorToast(ErrorCode.CHAT_STREAM_FAILED)
      } finally {
        done()
        streamingActiveRef.current = false
        setIsStreaming(false)
        if (timeoutIdRef.current) clearTimeout(timeoutIdRef.current)
      }
    },
    [
      conversation,
      dispatchThreads,
      onInput,
      onMessage,
      onConversationCreated,
      push,
      start,
      done,
      resetQueue,
      queryClient,
    ]
  )

  const abortChatStreaming = useCallback(
    (_reason: 'manual' | 'auto') => {
      if (isStreaming) {
        abortControllerRef.current?.abort()
        abortControllerRef.current = null
        streamingActiveRef.current = false
        setIsStreaming(false)
        dispatchThreads({ type: 'cancel' })
        toast.info('답변이 중단되었습니다. 새로고침 시 답변이 노출될 수 있습니다.')
      }
    },
    [isStreaming, dispatchThreads]
  )

  const resumeChatStreaming = useCallback(
    async (streamId: string, reqId: string) => {
      if (!conversation) return
      const conversationId = resolvedConversationIdRef.current ?? conversation.id
      if (!conversationId) return

      abortControllerRef.current?.abort()
      const controller = new AbortController()
      abortControllerRef.current = controller
      streamingActiveRef.current = true

      resetQueue()
      setIsStreaming(true)
      dispatchThreads({ type: 'truncate_after', data: { req_id: reqId } })
      dispatchThreads({ type: 'clear_thread', data: { req_id: reqId } })

      streamIdRef.current = streamId
      richResponseReceivedRef.current = false
      lastEventIdRef.current = null

      const processEvents = createSseEventProcessor({
        getReqId: () => reqId,
        dispatchThreads,
        push,
        done: () => {
          done()
          controller.abort()
        },
        onMessage,
        conversationId,
        richResponseReceivedRef,
        lastEventIdRef,
      })

      try {
        logger.debug('chat_stream_manual_resume_started')
        await fetchAndReadResumeStream({
          url: chatPaths.messageStream(conversationId, streamId),
          signal: controller.signal,
          reqId,
          processEvents,
          dispatchThreads,
          onGone: () => getChatSdkConfig().showErrorToast(ErrorCode.CHAT_STREAM_GONE),
        })
        logger.debug('chat_stream_manual_resume_completed')
      } catch (error: any) {
        if (error.name === 'AbortError') return
        dispatchThreads({
          type: 'error',
          data: { req_id: reqId, error_code: ErrorCode.CHAT_STREAM_RESUME_FAILED },
        })
        logger.error('chat_stream_manual_resume_failed')
        getChatSdkConfig().showErrorToast(ErrorCode.CHAT_STREAM_RESUME_FAILED)
      } finally {
        done()
        streamingActiveRef.current = false
        setIsStreaming(false)
      }
    },
    [conversation, dispatchThreads, onMessage, push, done, resetQueue]
  )

  return {
    isStreaming,
    resolvedConversationIdRef,
    streamingActiveRef,
    abortStream,
    requestChatStreaming,
    abortChatStreaming,
    resumeChatStreaming,
  }
}
