'use client'

import { useCallback, useState } from 'react'

import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { getChatSdkConfig } from 'chat-sdk/config/chat-sdk-config'
import { ErrorCode } from 'chat-sdk/errors/error-code'
import { chatService } from 'chat-sdk/services'
import type { Conversation, ConversationGroup } from 'chat-sdk/types/chat'
import type { ConversationListResponse, ConversationResponse } from 'chat-sdk/types/conversation'

import { ChatSessionType } from '../enums/chat-session-enum'
import { FeedbackCreate } from '../types/feedback'

// ── 헬퍼: 서버 응답 → UI 타입 변환 ───────────────────────────
function toConversation(res: ConversationResponse): Conversation {
  return {
    id: res.id,
    user_id: res.user_id ?? '',
    title: res.title ?? '새 대화',
    message_count: res.message_count ?? 0,
    created_at: new Date(res.created_at),
    updated_at: new Date(res.updated_at),
    type: (res.session_type as ChatSessionType) ?? ChatSessionType.Conversation,
  }
}

// ── 헬퍼: 날짜 기준 그룹핑 ────────────────────────────────────
function groupConversations(conversations: Conversation[]): ConversationGroup[] {
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const yesterday = new Date(today.getTime() - 86_400_000)
  const weekAgo = new Date(today.getTime() - 7 * 86_400_000)

  const groups: Record<string, Conversation[]> = {
    오늘: [],
    어제: [],
    '이번 주': [],
    이전: [],
  }

  conversations.forEach((conv) => {
    const d = conv.updated_at
    if (d >= today) groups['오늘'].push(conv)
    else if (d >= yesterday) groups['어제'].push(conv)
    else if (d >= weekAgo) groups['이번 주'].push(conv)
    else groups['이전'].push(conv)
  })

  return Object.entries(groups)
    .filter(([, items]) => items.length > 0)
    .map(([label, items]) => ({ label, items }))
}

// ── Hook ──────────────────────────────────────────────────────
export function useChat() {
  const queryClient = useQueryClient()
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null)

  // 대화 목록 조회
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ['conversations'],
    queryFn: () => chatService.listConversations({ page: 1, size: 100 }),
    staleTime: 5 * 60 * 1000,
  })

  const conversations: Conversation[] = (data?.conversations ?? []).map(toConversation)
  const activeConversation = conversations.find((c) => c.id === activeConversationId) ?? null

  // 대화 생성
  const { mutateAsync: createMutation } = useMutation({
    mutationFn: () => chatService.createConversation({}),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['conversations'] }),
  })

  // 대화 삭제
  const { mutateAsync: deleteMutation } = useMutation({
    mutationFn: (id: string) => chatService.deleteConversation(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['conversations'] }),
    onError: () => getChatSdkConfig().showErrorToast(ErrorCode.CHAT_DELETE_FAILED),
  })

  // 대화 이름 변경
  const { mutateAsync: updateMutation } = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      chatService.updateConversation(id, { title }),
    onMutate: async ({ id, title }) => {
      await queryClient.cancelQueries({ queryKey: ['conversations'] })
      await queryClient.cancelQueries({ queryKey: ['conversation', id] })

      const previousData = queryClient.getQueryData<ConversationListResponse>(['conversations'])

      if (previousData) {
        queryClient.setQueryData<ConversationListResponse>(['conversations'], {
          ...previousData,
          conversations: previousData.conversations.map((conv) =>
            conv.id === id ? { ...conv, title } : conv
          ),
        })
      }

      const previousConversation = queryClient.getQueryData<ConversationResponse>([
        'conversation',
        id,
      ])
      if (previousConversation) {
        queryClient.setQueryData<ConversationResponse>(['conversation', id], {
          ...previousConversation,
          title,
        })
      }

      return { previousData, previousConversation }
    },
    onError: (_err, variables, context) => {
      if (context?.previousData) {
        queryClient.setQueryData(['conversations'], context.previousData)
      }
      if (context?.previousConversation) {
        queryClient.setQueryData(['conversation', variables.id], context.previousConversation)
      }
      getChatSdkConfig().showErrorToast(ErrorCode.CHAT_RENAME_FAILED)
    },
    onSettled: (_data, _error, variables) => {
      queryClient.invalidateQueries({ queryKey: ['conversations'] })
      queryClient.invalidateQueries({ queryKey: ['conversation', variables.id] })
    },
  })

  // 피드백 전송
  const { mutateAsync: createFeedbackMutation } = useMutation({
    mutationFn: (feedbackRequest: FeedbackCreate) => {
      return chatService.createFeedback(feedbackRequest)
    },
    onSuccess: () => {
      toast.success('피드백 전송 성공')
    },
    onError: () => {
      getChatSdkConfig().showErrorToast(ErrorCode.CHAT_FEEDBACK_FAILED)
    },
  })

  // ── 액션 ─────────────────────────────────────────────────────

  const selectConversation = useCallback((id: string) => {
    setActiveConversationId(id)
  }, [])

  const newConversation = useCallback(async () => {
    const res = await createMutation()
    setActiveConversationId(res.id)
  }, [createMutation])

  const deleteConversation = useCallback(
    async (id: string) => {
      await deleteMutation(id)
      setActiveConversationId((prev) => (prev === id ? null : prev))
    },
    [deleteMutation]
  )

  const renameConversation = useCallback(
    async (id: string, newTitle: string) => {
      await updateMutation({ id, title: newTitle })
    },
    [updateMutation]
  )

  const createFeedbackMessage = useCallback(
    async (feedback: FeedbackCreate) => {
      await createFeedbackMutation(feedback)
    },
    [createFeedbackMutation]
  )

  return {
    conversations,
    conversationGroups: groupConversations(conversations),
    activeConversationId,
    activeConversation,
    isLoading,
    isError,
    refetch,
    selectConversation,
    newConversation,
    deleteConversation,
    renameConversation,
    createFeedbackMessage,
  }
}
