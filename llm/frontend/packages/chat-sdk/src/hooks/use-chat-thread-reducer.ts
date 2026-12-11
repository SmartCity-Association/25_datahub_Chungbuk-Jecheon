import { useReducer, type Reducer } from 'react'

import { produce, type Draft } from 'immer'

import { getChatSdkConfig } from 'chat-sdk/config/chat-sdk-config'
import type { ChatHistory } from 'chat-sdk/types/chat'
import type { ChatSessionFile } from 'chat-sdk/types/chat-session'
import { safeParse } from 'chat-sdk/utils/json-util'
import { isNotEmpty } from 'chat-sdk/utils/primitive-util'

import { ChatThreadActionType } from '../enums/chat-streaming-enum'

import type {
  ChatInputThread,
  ChatResponseThread,
  ChatThread,
  ChatThreadAction,
  ChatThreadState,
} from '../types/thread'

export type { ChatInputThread, ChatResponseThread, ChatThread, ChatThreadAction, ChatThreadState }

const resolveChatThreadEventType = (eventType: string): string => {
  switch (eventType) {
    case 'user':
      return 'input'
    case 'message_delta':
      return 'message'
    default:
      return eventType
  }
}

const resolveChatThreadEventData = (
  eventType: string,
  content: string,
  meta?: any
): {
  content?: string | string[]
  text?: string
  files?: unknown
  meta?: unknown
  sources?: unknown[]
  rich_response?: unknown
} => {
  switch (eventType) {
    case 'message_delta':
      return {
        text: content,
      }
    case 'process_files':
      return {
        files: safeParse(meta?.files) ?? [],
      }
    case 'tool_result':
      return safeParse(meta?.tool_result) ?? {}
    case 'recommended_question':
      return {
        content: [content],
      }
    case 'sources':
      return {
        sources: safeParse(content) ?? [],
      }
    case 'rich_response':
      return {
        rich_response: safeParse(content),
      }
    default:
      return {
        content,
        meta,
      }
  }
}

type ResponseDraft = Draft<ChatResponseThread>

const updateResponseThread = (
  threads: ChatThreadState,
  reqId: string,
  update: (response: ResponseDraft) => void
): ChatThreadState =>
  produce(threads, (draft) => {
    const response = draft.find(
      (thread) => thread.type === 'response' && thread.req_id === reqId
    )

    if (response?.type === 'response') update(response)
  })

const updateMessageDelta = (
  response: ResponseDraft,
  messageId: string | undefined,
  delta: string
) => {
  const event = response.events.find(
    (event) => event.type === 'message' && event.message_id === messageId
  )

  if (event && event.type === 'message') {
    event.data.text += event.data.delta
    event.data.delta = delta
    return
  }

  response.events.push({
    type: 'message',
    message_id: messageId,
    data: { text: '', delta },
  })
}

const commitMessageDelta = (
  response: ResponseDraft,
  messageId: string | undefined
) => {
  const event = response.events.find(
    (event) => event.type === 'message' && event.message_id === messageId
  )

  if (event && event.type === 'message') {
    event.data.text += event.data.delta
    event.data.delta = ''
  }
}

// FIXME inbound(event data)와 outbound(query)을 pairing할 기준이 없음
// -> client side에서 req_id를 생성하여 전달하는 방법 고려
// dispathchThreads({type:'input', data : {query, files}})
//=> dispatchThreads(thread, {type:'input', data:{query, files} })
const reducer: Reducer<ChatThreadState, ChatThreadAction> = (threads, action) => {
  switch (action.type) {
    case ChatThreadActionType.Reset: {
      return []
    }

    case ChatThreadActionType.ClearThread: {
      return threads.map((thread) => {
        if (thread.type === 'response' && thread.req_id === action.data.req_id) {
          return produce(thread, (draft) => {
            // 이벤트를 비우고 초기 start 상태로 재설정
            draft.events = [
              {
                type: 'start',
                data: {},
              },
            ]
            draft.is_cancelled = false
            draft.is_blocked = false
          })
        }
        return thread
      })
    }

    case ChatThreadActionType.TruncateAfter: {
      const targetIndex = threads.findIndex(
        (thread) => thread.type === 'response' && thread.req_id === action.data.req_id
      )
      if (targetIndex >= 0) {
        // 타겟 스레드까지만 남기고 그 이후는 모두 삭제 (slice는 두 번째 인자가 exclusive이므로 +1)
        return threads.slice(0, targetIndex + 1)
      }
      return threads
    }

    case ChatThreadActionType.Cancel: {
      return threads.map((thread, index) => {
        const isLast = index === threads.length - 1

        if (thread.type === 'response' && isLast) {
          return produce(thread, (draft) => {
            draft.is_cancelled = true
          })
        }

        return thread
      })
    }

    case ChatThreadActionType.Restore: {
      const historyRequests: ChatHistory['requests'] = action.data.chat_history?.requests ?? []

      return historyRequests.reduce((acc, cur) => {
        const { req_id, like = 0, messages } = cur

        // message_delta 이벤트에서 messagePrimaryId 추출
        const deltaMsg = messages.find(({ event }) => event === 'message_delta')
        const messagePrimaryId = deltaMsg?.messagePrimaryId
        const langfuseTraceId = deltaMsg?.langfuseTraceId ?? ''
        const userMessages = messages.filter(({ event }) => event === 'user')

        const inputThreads: ChatThread[] = userMessages.map(
          ({ content, messagePrimaryId, files }) => ({
            req_id,
            type: 'input' as const,
            is_history: true,
            files,
            query: content,
            messagePrimaryId,
          })
        )

        const responseThread: ChatThread = {
          req_id,
          type: 'response' as const,
          is_history: true,
          like,
          messagePrimaryId,
          langfuseTraceId,
          events: messages
            .filter(({ event }) => event !== 'user')
            .map(({ message_id, event, content, meta }) => ({
              message_id,
              tool_call_id: meta?.tool_call_id,
              type: resolveChatThreadEventType(event),
              data: resolveChatThreadEventData(event, content, meta),
            }))
            .reduce((acc: ChatResponseThread['events'], cur) => {
              const matched = acc.find(
                (message) => message.type === cur.type && message.message_id === cur.message_id
              )

              if (matched && cur.type === 'recommended_question') {
                matched.data.content = [matched.data.content, cur.data.content]
                  .filter(isNotEmpty)
                  .flat()
              } else {
                acc.push(cur)
              }

              return acc
            }, []),
        }

        return acc.concat([...inputThreads, responseThread])
      }, [] as ChatThread[])
    }

    case ChatThreadActionType.Input: {
      return [
        ...threads,
        {
          type: 'input',
          query: action.data.query,
          // 서버 전송용 ChatSessionFile shape를 말풍선이 읽는 AttachedFile shape로 변환
          files: action.data.files?.map((file: ChatSessionFile) => ({
            id: file.file_id,
            name: file.name,
            size: file.size,
            type: file.file_type ?? undefined,
            status: 'done' as const,
          })),
          ...(action.data.req_id ? { req_id: action.data.req_id } : {}),
        },
      ]
    }

    case ChatThreadActionType.Start: {
      const _threads = [...threads]
      const clientReqId = action.data.client_req_id

      const lastInputThreadIndex = clientReqId
        ? _threads.findLastIndex((t) => t.type === 'input' && t.req_id === clientReqId)
        : _threads.findLastIndex((t) => t.type === 'input' && !t.req_id)

      if (lastInputThreadIndex >= 0) {
        _threads[lastInputThreadIndex] = produce(_threads[lastInputThreadIndex], (draft) => {
          if (!draft.req_id || draft.req_id === clientReqId) {
            draft.req_id = action.data.req_id
          }
        })
      }

      return _threads.concat({
        req_id: action.data.req_id,
        stream_id: action.data.stream_id,
        type: 'response',
        like: 0,
        langfuseTraceId: '',
        events: [
          {
            type: 'start',
            data: {},
          },
        ],
      })
    }

    case ChatThreadActionType.Done: {
      return updateResponseThread(threads, action.data.req_id, (response) => {
        commitMessageDelta(response, action.data.message_id)
      })
    }
    case ChatThreadActionType.MessageStart:
    case ChatThreadActionType.MessageDelta: {
      return updateResponseThread(threads, action.data.req_id, (response) => {
        updateMessageDelta(response, action.data.message_id, action.data.delta)
      })
    }

    case ChatThreadActionType.RichResponse: {
      return updateResponseThread(threads, action.data.req_id, (response) => {
        response.events.push({
          type: ChatThreadActionType.RichResponse,
          data: { rich_response: action.data.rich_response },
        })
      })
    }

    case ChatThreadActionType.Metadata: {
      return updateResponseThread(threads, action.data.req_id, (response) => {
        if (action.data.metadata?.langfuse_trace_id) {
          response.langfuseTraceId = action.data.metadata.langfuse_trace_id
        }
        if (action.data.metadata?.stream_id) {
          response.stream_id = action.data.metadata.stream_id
        }
        if (action.data.metadata?.message_id) {
          response.messagePrimaryId = action.data.metadata.message_id
        }
        response.events.push({
          type: ChatThreadActionType.Metadata,
          data: { metadata: action.data.metadata },
        })
      })
    }

    case ChatThreadActionType.FollowUpQuestions: {
      return threads.map((thread) => {
        if (thread.type === 'response' && thread.req_id === action.data.req_id) {
          return produce(thread, (draft) => {
            const event = draft.events.find(
              (event) =>
                event.type === ChatThreadActionType.FollowUpQuestions &&
                event.data.message_id === action.data.message_id
            )

            if (event) {
              event.data.content = event.data.content.concat([action.data.content])
            } else {
              draft.events.push({
                type: ChatThreadActionType.FollowUpQuestions,
                data: {
                  message_id: action.data.message_id,
                  content: [action.data.content],
                },
              })
            }
          })
        }

        return thread
      })
    }

    case ChatThreadActionType.Sources: {
      return updateResponseThread(threads, action.data.req_id, (response) => {
        response.events.push({
          type: ChatThreadActionType.Sources,
          data: { sources: action.data.sources },
        })
      })
    }

    case ChatThreadActionType.Block: {
      return threads.map((thread) => {
        if (thread.type === 'response' && thread.req_id === action.data.req_id) {
          return produce(thread, (draft) => {
            draft.events = draft.events.concat({
              type: ChatThreadActionType.Block,
              message_id: action.data.message_id,
              data: {
                meta: action.data,
              },
            })
          })
        }

        return thread
      })
    }

    case ChatThreadActionType.Error: {
      return threads.map((thread) => {
        if (thread.type === 'response' && thread.req_id === action.data.req_id) {
          return produce(thread, (draft) => {
            draft.is_blocked = getChatSdkConfig().isCriticalError(action.data.error_code)
            draft.events = draft.events.concat({
              type: ChatThreadActionType.Error,
              data: {
                meta: {
                  error_code: action.data.error_code,
                },
              },
            })
          })
        }

        return thread
      })
    }

    case ChatThreadActionType.Like: {
      return updateResponseThread(threads, action.data.req_id, (response) => {
        // 같은 값 toggle
        response.like = response.like === action.data.like ? 0 : action.data.like
      })
    }

    default: {
      return threads
    }
  }
}

export function useChatThreadReducer() {
  return useReducer(reducer, [])
}
