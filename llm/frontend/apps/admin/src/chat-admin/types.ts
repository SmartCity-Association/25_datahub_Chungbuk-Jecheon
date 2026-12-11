import type { RawSource } from './lib/group-sources'

/** 청크가 아니라 "문서" 하나를 뜻한다. 같은 문서의 여러 청크는 groupSourcesByDocument로 합쳐진다. */
export type ChatSource = {
  /** 그룹 키 겸 렌더 key. document_id가 없으면 문서명이 들어온다. */
  documentId: string
  /**
   * 원문 다운로드에 쓰는 chat-api document_id. documentId와 달리 문서명으로 대체하지 않는다.
   * 없으면 원문을 받을 수 없으므로 칩을 누를 수 없게 그린다.
   */
  downloadId?: string
  fileName: string
  /** 합쳐진 페이지 표기. 예: "p.1, 2". 페이지 번호가 하나도 없으면 "-". */
  page: string
}

export type AnswerSection = {
  heading?: string
  text: string
  footnote?: number
}

export type UserMessage = {
  id: string
  role: 'user'
  content: string
}

export type AssistantMessage = {
  id: string
  role: 'assistant'
  /** chat-api DB 메시지 ID(피드백 대상). 스트리밍은 metadata, 이력은 message.id에서 온다. */
  messageId?: string
  sections: AnswerSection[]
  sources: ChatSource[]
  /** 묶기 전 청크 단위 출처. 본문 각주와 출처 칩의 유사도 표기에 쓴다(build-footnotes). */
  rawSources?: RawSource[]
  /** chat-api가 SSE로 내려주는 추천 질문(data-follow-up 파트). */
  followUps?: string[]
  /** chat-api rich_response(data-rich-response 파트). 블록이 있으면 본문 아래에 렌더한다. */
  richResponse?: RichResponse | null
  /** chat-api 가 기록한 처리 결과. 'failed' 면 답변이 없는 턴이다. 이력에서만 온다. */
  status?: string
  meta?: {
    latency: string
    tokens: string
  }
}

export type ChatMessage = UserMessage | AssistantMessage

/**
 * chat-api rich_response 계약의 admin 로컬 미러.
 * 원본은 `packages/chat-sdk/src/types/message.ts`지만 admin은 chat-sdk에 의존하지 않는다.
 * 필드를 늘릴 때는 원본과 이름을 맞춘다.
 */
export type RichResponseAction = {
  key: string
  text: string
}

export type RichResponseItem = {
  key: string
  text: string
}

export type RichResponseButtonBlock = {
  type: 'button'
  key: string
  text: string
  actions: RichResponseAction[]
}

export type RichResponseCardBlock = {
  type: 'card'
  key: string
  text: string
  description?: string | null
  items?: RichResponseItem[]
  actions?: RichResponseAction[]
}

export type RichResponseListBlock = {
  type: 'list'
  key: string
  text: string
  items: RichResponseItem[]
}

export type RichResponseBlock =
  | RichResponseButtonBlock
  | RichResponseCardBlock
  | RichResponseListBlock

export type RichResponseBlocksContent = {
  type?: 'blocks'
  blocks: RichResponseBlock[]
}

/** format이 markdown/text면 content는 문자열이고, 본문 렌더와 중복이라 표시하지 않는다. */
export type RichResponse = {
  format?: 'json' | 'markdown' | 'text' | 'button' | 'card'
  content: string | RichResponseBlocksContent
  fallback_text: string
}

export type FeedbackRating = 'like' | 'dislike'

/** chat-api ChatSessionType 값. admin은 chat-sdk에 의존하지 않아 로컬로 미러한다. */
export type SessionQueryType = 'CONVERSATION' | 'DOCUMENT'

export type ConversationType = '일반 질의' | '문서 기반 질의'

export type SessionInfo = {
  userId: string
  sessionId: string
  startedAt: string
  conversationType: ConversationType
}

export type HistoryIconVariant = 'chat' | 'file'

export type HistoryItem = {
  id: string
  conversationId: string
  title: string
  time: string
  icon: HistoryIconVariant
}

export type HistoryGroup = {
  label: string
  items: HistoryItem[]
}
