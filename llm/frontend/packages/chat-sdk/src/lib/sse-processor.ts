import type { MutableRefObject } from 'react'

import type { ChatThreadAction } from 'chat-sdk/hooks/use-chat-thread-reducer'
import { ErrorCode } from 'chat-sdk/errors/error-code'
import { safeParse } from 'chat-sdk/utils/json-util'
import { requestIdleCallbackSafe } from 'chat-sdk/utils/schedule-util'
import { parseSseChunk } from 'chat-sdk/utils/sse-util'

import { ChatStreamEventType, ChatThreadActionType } from '../enums/chat-streaming-enum'

export type SseEventProcessorOptions = {
  getReqId: () => string | null
  dispatchThreads: (action: ChatThreadAction) => void
  push: (text: string) => void
  done: () => void
  onStreamEvent?: (data: { run_id: string; stream_id: string }) => void
  onEachEvent?: () => void
  onMessage?: (payload: { conversationId: string; type: string; data: any }) => void
  conversationId: string
  richResponseReceivedRef: MutableRefObject<boolean>
  lastEventIdRef: MutableRefObject<string | null>
}

export function createSseEventProcessor(opts: SseEventProcessorOptions) {
  return function processEvents(events: ReturnType<typeof parseSseChunk>['events']) {
    for (const { id, event, data: rawData } of events) {
      opts.onEachEvent?.()
      if (id !== undefined) opts.lastEventIdRef.current = id

      const data = safeParse(rawData) ?? {}
      const reqId = opts.getReqId()

      if (event === ChatStreamEventType.Stream) {
        opts.onStreamEvent?.(data as { run_id: string; stream_id: string })
      } else if (event === ChatStreamEventType.Error) {
        opts.dispatchThreads({
          type: ChatThreadActionType.Error,
          data: { req_id: reqId, error_code: ErrorCode.CHAT_STREAM_FAILED },
        })
      } else if (event === ChatStreamEventType.Done) {
        opts.done()
        opts.dispatchThreads({
          type: ChatThreadActionType.Done,
          data: { req_id: reqId, ok: true },
        })
      } else if (event === ChatStreamEventType.Message) {
        switch (data.type) {
          case ChatThreadActionType.RichResponse:
            opts.richResponseReceivedRef.current = true
            opts.dispatchThreads({
              type: ChatThreadActionType.RichResponse,
              data: { req_id: reqId, rich_response: data.data },
            })
            break
          case ChatThreadActionType.Sources:
            opts.dispatchThreads({
              type: ChatThreadActionType.Sources,
              data: { req_id: reqId, sources: data.data },
            })
            break
          case ChatThreadActionType.Metadata:
            opts.dispatchThreads({
              type: ChatThreadActionType.Metadata,
              data: { req_id: reqId, metadata: data.data },
            })
            break
          case 'follow_up':
          case ChatThreadActionType.FollowUpQuestions:
            data.data.forEach((q: string, idx: number) => {
              opts.dispatchThreads({
                type: ChatThreadActionType.FollowUpQuestions,
                data: { req_id: reqId, message_id: `${reqId}-${idx}`, content: q },
              })
            })
            break
          case 'token':
            opts.push(data.data)
            opts.dispatchThreads({
              type: ChatThreadActionType.MessageDelta,
              data: { req_id: reqId, delta: data.data },
            })
            break
        }
      }

      if (opts.onMessage) {
        requestIdleCallbackSafe(() => {
          opts.onMessage!({ conversationId: opts.conversationId, type: event, data })
        })
      }
    }
  }
}
