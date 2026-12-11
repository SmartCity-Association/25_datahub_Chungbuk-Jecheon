/**
 * chat-api 메시지 응답을 useChat 초기 시드용 UIMessage로 변환한다.
 * admin은 chat-sdk를 의존하지 않으므로 렌더에 필요한 최소 필드만 로컬 정의한다.
 *
 * 데이터 파트는 text + data-sources + data-follow-up + data-rich-response.
 * rich_response는 스트리밍 때만 쓰던 것을 이력에도 복원한다 — 서버가 MessageListResponse에
 * 이미 실어 보내는데(chat-api schemas/message.py) 화면이 버리고 있어 새로고침하면 블록이
 * 사라졌다. phase는 여전히 제외한다(진행 표시라 이력에 의미가 없다).
 */

export type ChatApiMessage = {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  sources?: unknown[]
  follow_up_questions?: string[]
  /** { format, content } 형태. 렌더러가 검사하므로 여기서는 통과만 시킨다. */
  rich_response?: unknown
  /** chat-api 가 기록한 처리 결과. 실패한 턴은 'failed' 로 온다(schemas/message.py). */
  status?: string | null
}

export type ChatApiMessageList = {
  messages?: ChatApiMessage[]
}

export type AdminUIMessagePart =
  | { type: 'text'; text: string }
  | { type: 'data-sources'; data: unknown }
  | { type: 'data-follow-up'; data: unknown }
  | { type: 'data-rich-response'; data: unknown }
  | { type: 'data-status'; data: string }

export type AdminUIMessage = {
  id: string
  role: 'user' | 'assistant'
  parts: AdminUIMessagePart[]
}

function mapMessage(message: ChatApiMessage): AdminUIMessage | null {
  if (message.role !== 'user' && message.role !== 'assistant') return null

  const parts: AdminUIMessagePart[] = [{ type: 'text', text: message.content ?? '' }]

  if (message.role === 'assistant') {
    if (Array.isArray(message.sources) && message.sources.length > 0) {
      parts.push({ type: 'data-sources', data: message.sources })
    }
    if (Array.isArray(message.follow_up_questions) && message.follow_up_questions.length > 0) {
      parts.push({ type: 'data-follow-up', data: message.follow_up_questions })
    }
    // 스트리밍이 쓰는 파트 이름과 같아야 한다(admin-chat-panel의 collectDataPart 대상).
    if (message.rich_response) {
      parts.push({ type: 'data-rich-response', data: message.rich_response })
    }
    // 본문이 비었는지로 실패를 추측하지 않는다. 서버가 남긴 status 를 그대로 쓴다.
    if (message.status) {
      parts.push({ type: 'data-status', data: message.status })
    }
  }

  return { id: message.id, role: message.role, parts }
}

/**
 * 서버는 이력을 최신순(created_at DESC)으로 내려준다 — 페이징 API의 계약이고
 * docstring에도 명시돼 있다(chat-api routes/messages.py). 표시 순서를 뒤집는 것은
 * 프론트 몫이며, 대민 챗봇도 같은 API에 같은 처리를 한다(chat-thread.tsx).
 * admin에만 이 처리가 빠져 있어 답변이 질문 위에 그려졌다.
 */
export function mapMessagesToUIMessages(
  list: ChatApiMessageList | null | undefined
): AdminUIMessage[] {
  const messages = list?.messages
  if (!Array.isArray(messages)) return []
  return [...messages]
    .reverse()
    .map(mapMessage)
    .filter((message): message is AdminUIMessage => message !== null)
}
