import { ChatThreadActionType } from 'chat-sdk/enums/chat-streaming-enum'
import { ChatHistory, ChatHistoryMessage, ChatHistoryRequest } from 'chat-sdk/types/chat'
import type { MessageResponse } from 'chat-sdk/types/message'

type MessagePair = {
  user: MessageResponse
  assistant: MessageResponse | null
}

type CommonMessageInfo = {
  messagePrimaryId: string
  langfuseTraceId: string
}

/**
 * 서버 응답인 평탄한 메시지 배열을 채팅 UI가 사용하는 `ChatHistory` 구조로 변환합니다.
 * @remarks
 * user-assistant 를 하나의 request 로 구성
 * assistant 를 content/resource/followup_question/rich_response
 * (서버 응답에서는 req, res 각각이 공통으로 소유하는 pair id 가 없다.)
 *
 * @param messages - 서버에서 시간 순으로 정렬되어 내려온 평탄한 메시지 배열
 * @returns 요청 단위(`requests`)로 grouped chat history
 */

const pairUserWithAssistant = (messages: MessageResponse[]): MessagePair[] => {
  const pairs: MessagePair[] = []
  messages.forEach((msg, i) => {
    if (msg.role !== 'user') return
    const next = messages[i + 1]
    pairs.push({ user: msg, assistant: next?.role === 'assistant' ? next : null })
  })
  return pairs
}

const toUserEvent = (user: MessageResponse, langfuseTraceId: string): ChatHistoryMessage => {
  return {
    event: 'user',
    content: user.content,
    messagePrimaryId: user.id,
    langfuseTraceId,
    files: user.files?.map((f) => ({
      id: f.file_id,
      name: f.name,
      size: f.size,
      type: f.file_type,
      status: 'done',
    })),
  }
}

const toAssistantEvents = (
  assistant: MessageResponse,
  common: CommonMessageInfo
): ChatHistoryMessage[] => {
  const events: ChatHistoryMessage[] = [
    { event: ChatThreadActionType.MessageDelta, content: assistant.content, ...common },
  ]
  assistant.follow_up_questions?.forEach((q) => {
    events.push({ event: ChatThreadActionType.FollowUpQuestions, content: q, ...common })
  })

  if (assistant.sources?.length) {
    events.push({
      event: ChatThreadActionType.Sources,
      content: JSON.stringify(assistant.sources),
      ...common,
    })
  }

  if (assistant.rich_response) {
    events.push({
      event: ChatThreadActionType.RichResponse,
      content: JSON.stringify(assistant.rich_response),
      ...common,
    })
  }

  return events
}

export function convertMessageHistory(messages: MessageResponse[]): ChatHistory {
  const requests = pairUserWithAssistant(messages).map<ChatHistoryRequest>(
    ({ user, assistant }) => {
      const langfuseTraceId = assistant?.metadata?.langfuse_trace_id ?? ''
      const common: CommonMessageInfo = { messagePrimaryId: user.id, langfuseTraceId }

      return {
        req_id: assistant?.run_id ?? assistant?.id ?? user.id,
        messages: [
          toUserEvent(user, langfuseTraceId),
          ...(assistant ? toAssistantEvents(assistant, common) : []),
        ],
      }
    }
  )

  return { requests }
}
