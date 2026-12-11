'use client'

import { useCallback, useState } from 'react'

import { useQuery, useQueryClient } from '@tanstack/react-query'

import { adminChatFetch } from '@/auth/admin-chat-fetch'
import {
  type AdminUIMessage,
  type ChatApiMessageList,
  mapMessagesToUIMessages,
} from '@/chat-admin/lib/map-messages'

const CONVERSATIONS_QUERY_KEY = ['admin-chat', 'conversations'] as const

/** 과거 메시지 한 번에 가져오는 건수. chat-api는 size 최대 100을 허용한다. */
export const MESSAGE_PAGE_SIZE = 20

export type AdminConversationSummary = {
  id: string
  title?: string | null
  admin_id?: string | null
  created_at?: string
  updated_at?: string
  message_count?: number
  session_type?: string
}

type ConversationListResponse = {
  conversations?: AdminConversationSummary[]
}

/** chat-api `GET /messages/{id}` 응답 중 페이징에 쓰는 필드. */
type MessageListResponse = ChatApiMessageList & {
  page?: number
  size?: number
  total?: number
  has_next?: boolean
}

/** 한 페이지 조회 결과. `hasNext`가 true면 더 오래된 메시지가 남아 있다. */
export type AdminMessagePage = {
  messages: AdminUIMessage[]
  page: number
  hasNext: boolean
}

/**
 * chat-api는 "없는 대화"와 "내 것이 아닌 대화"를 구분하지 않고 둘 다 404로 응답한다
 * (다른 관리자의 대화 ID 존재 자체를 노출하지 않기 위한 설계). 따라서 FE도 403 분기를
 * 만들지 않고 404 하나로 처리한다.
 */
export class ChatApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ChatApiError'
    this.status = status
  }
}

function chatApiError(status: number, fallback: string): ChatApiError {
  if (status === 404) return new ChatApiError(status, '대화를 찾을 수 없습니다.')
  // adminChatFetch가 갱신 후 재시도까지 한 뒤의 401이다. 세션이 끝났다면 이미 로그인 화면으로 이동한다.
  if (status === 401) {
    return new ChatApiError(status, '채팅 서버 인증에 실패했습니다. 잠시 후 다시 시도해 주세요.')
  }
  return new ChatApiError(status, fallback)
}

/**
 * 어드민 채팅의 활성 대화ID 보유 + 목록/이력 조회 훅.
 * 챗봇 `use-streaming-action.ts`의 대화ID 보유 원칙을 chat-sdk 의존 없이 로컬로 미러한다.
 * - 활성 대화ID는 이 화면이 살아 있는 동안만 들고 있는다. 저장하지 않으므로 화면에
 *   다시 들어오면(새로고침·탭 이동 후 재진입) 언제나 일반 질의 새 대화로 시작한다.
 * - 첫 턴에 서버가 통지한 대화ID는 `registerCreatedConversation`으로 반영한다.
 * - 대화 선택 시 과거 메시지를 로드해 useChat 시드용 UIMessage[]로 반환한다.
 */
export function useAdminConversation() {
  const queryClient = useQueryClient()
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null)

  const conversationsQuery = useQuery({
    queryKey: CONVERSATIONS_QUERY_KEY,
    queryFn: async (): Promise<AdminConversationSummary[]> => {
      const res = await adminChatFetch('/api/chat/conversations?page=1&size=50')
      if (!res.ok) throw chatApiError(res.status, '대화 목록 조회에 실패했습니다.')
      const data = (await res.json()) as ConversationListResponse
      return data.conversations ?? []
    },
  })

  // 세션 정보 패널이 쓰는 단건 조회. 목록에 없는 대화(방금 생성)도 채워진다.
  const activeConversationQuery = useQuery({
    queryKey: [...CONVERSATIONS_QUERY_KEY, activeConversationId],
    enabled: Boolean(activeConversationId),
    // 지워진 대화를 가리키면 몇 번을 물어도 404다. 4xx는 재시도하지 않는다.
    retry: (failureCount, error) =>
      error instanceof ChatApiError && error.status >= 400 && error.status < 500
        ? false
        : failureCount < 2,
    queryFn: async (): Promise<AdminConversationSummary | null> => {
      if (!activeConversationId) return null
      const res = await adminChatFetch(`/api/chat/conversations/${activeConversationId}`)
      if (!res.ok) throw chatApiError(res.status, '대화 정보 조회에 실패했습니다.')
      return (await res.json()) as AdminConversationSummary
    },
  })

  /**
   * 과거 메시지 한 페이지를 읽는다.
   *
   * chat-api는 최신순(created_at DESC)으로 내려주므로 page가 커질수록 더 오래된 구간이다
   * (routes/messages.py). 화면 순서(오래된→최신)로 뒤집는 것은 mapMessagesToUIMessages가
   * 하고, 위로 스크롤할 때 이 결과를 기존 목록 **앞에** 붙이면 된다.
   * `has_next`는 서버가 total 기준으로 계산해 내려준다.
   */
  const loadMessages = useCallback(
    async (conversationId: string, page = 1): Promise<AdminMessagePage> => {
      const res = await adminChatFetch(
        `/api/chat/conversations/${conversationId}/messages?page=${page}&size=${MESSAGE_PAGE_SIZE}`
      )
      if (!res.ok) throw chatApiError(res.status, '과거 메시지 조회에 실패했습니다.')
      const data = (await res.json()) as MessageListResponse
      return {
        messages: mapMessagesToUIMessages(data),
        page: data.page ?? page,
        hasNext: Boolean(data.has_next),
      }
    },
    []
  )

  /** 대화를 선택하고 과거 메시지 첫 페이지를 로드한다. 반환값을 useChat `setMessages`에 시드한다. */
  const selectConversation = useCallback(
    async (conversationId: string): Promise<AdminMessagePage> => {
      setActiveConversationId(conversationId)
      return loadMessages(conversationId, 1)
    },
    [loadMessages]
  )

  /** "새 대화": 활성 대화ID를 초기화한다(다음 전송에서 서버가 새 대화를 생성). */
  const startNewConversation = useCallback(() => {
    setActiveConversationId(null)
  }, [])

  /**
   * 메시지 없이 빈 대화를 먼저 만든다.
   *
   * 문서 기반 질의는 "문서 먼저, 질문 나중"이라 첨부 시점에 대화가 이미 있어야 한다.
   * chat-api는 `POST /conversations`에서 `session_type`을 받고(schemas/conversation.py),
   * 첨부는 세션 유형만 보므로(`_ensure_document_session`) 메시지가 0건이어도 업로드된다.
   * 대민 챗봇도 파일을 고른 시점에 대화를 만든다(apps/chatbot chat/page.tsx).
   */
  const createConversation = useCallback(
    async (sessionType: 'CONVERSATION' | 'DOCUMENT'): Promise<string> => {
      const res = await adminChatFetch('/api/chat/conversations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_type: sessionType }),
      })
      if (!res.ok) throw chatApiError(res.status, '대화를 시작하지 못했습니다.')
      const created = (await res.json()) as { id: string }
      setActiveConversationId(created.id)
      queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY })
      return created.id
    },
    [queryClient]
  )

  /** 첫 턴에 서버가 `data-conversation-id`로 통지한 대화ID를 반영하고 목록을 갱신한다. */
  const registerCreatedConversation = useCallback(
    (conversationId: string) => {
      setActiveConversationId(conversationId)
      queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY })
    },
    [queryClient]
  )

  /** 목록만 다시 불러온다(외부에서 대화를 지운 뒤 등). */
  const refreshConversations = useCallback(() => {
    queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY })
  }, [queryClient])

  /** 대화 제목을 수정하고 목록을 갱신한다. */
  const renameConversation = useCallback(
    async (conversationId: string, title: string) => {
      const res = await adminChatFetch(`/api/chat/conversations/${conversationId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title }),
      })
      if (!res.ok) throw chatApiError(res.status, '대화 제목 수정에 실패했습니다.')
      await queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY })
    },
    [queryClient]
  )

  /** 대화를 삭제하고 목록을 갱신한다. 활성 대화가 삭제되면 활성ID를 비운다. */
  const deleteConversation = useCallback(
    async (conversationId: string) => {
      const res = await adminChatFetch(`/api/chat/conversations/${conversationId}`, { method: 'DELETE' })
      if (!res.ok) throw chatApiError(res.status, '대화 삭제에 실패했습니다.')
      if (conversationId === activeConversationId) setActiveConversationId(null)
      await queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY_KEY })
    },
    [activeConversationId, queryClient]
  )

  return {
    conversations: conversationsQuery.data ?? [],
    isLoadingConversations: conversationsQuery.isLoading,
    conversationsError: conversationsQuery.error as Error | null,
    activeConversation: activeConversationQuery.data ?? null,
    activeConversationId,
    selectConversation,
    startNewConversation,
    createConversation,
    refreshConversations,
    registerCreatedConversation,
    renameConversation,
    deleteConversation,
    loadMessages,
  }
}
