import { useEffect, useMemo, useState } from 'react'

import { useInfiniteQuery, useQuery } from '@tanstack/react-query'

import { ChatSessionType } from 'chat-sdk/enums/chat-session-enum'
import { ConversationActionType } from 'chat-sdk/enums/ui-statement-enum'
import { useConversationActions } from 'chat-sdk/providers/conversation-action-provider'
import { chatService } from 'chat-sdk/services'
import { convertMessageHistory } from 'chat-sdk/lib/chat-message-history'
import { navigationState } from '@/shared/lib/navigation-state'

import { MessageListResponse } from 'models/data-contracts'

const resolveSessionType = (searchParams: URLSearchParams) => {
  return searchParams.get('type') === ChatSessionType.Document
    ? ChatSessionType.Document
    : ChatSessionType.Conversation
}

const flattenChronologically = (pages: MessageListResponse[]) => {
  return pages
    .flatMap((page) => page.messages)
    .sort((a, b) => a.created_at.localeCompare(b.created_at))
}

export function useChatConversation(conversationId: string, searchParams: URLSearchParams) {
  const useConsumePendingQuery = () => {
    const [pendingQuery] = useState(() => {
      const query = navigationState.getPendingQuery()
      if (query) navigationState.clearPendingQuery()
      return query
    })
    return pendingQuery
  }

  const useConversationMeta = (
    conversationId: string,
    defaultType: ChatSessionType,
    enabled: boolean
  ) => {
    const { data, isError } = useQuery({
      queryKey: ['conversation', conversationId],
      queryFn: () => chatService.getConversation(conversationId),
      enabled,
      retry: false,
      staleTime: 30_000,
    })

    const conversation = useMemo(
      () => ({
        id: conversationId,
        title: data?.title ?? '새로운 대화',
        type: (data?.session_type as ChatSessionType) ?? defaultType,
      }),
      [conversationId, data?.title, data?.session_type, defaultType]
    )
    return { conversation, isError }
  }

  const useMessageHistory = (conversationId: string, enabled: boolean) => {
    const { data, isError, fetchNextPage, hasNextPage, isFetchingNextPage, isLoading } =
      useInfiniteQuery({
        queryKey: ['messages', conversationId],
        queryFn: ({ pageParam = 1 }) =>
          chatService.listMessages(conversationId, { page: pageParam, size: 20 }),
        getNextPageParam: (listPage) => (listPage.has_next ? listPage.page + 1 : undefined),
        initialPageParam: 1,
        enabled,
        retry: false,
        staleTime: 30_000,
      })

    const chatHistory = useMemo(() => {
      if (!data) return null
      const messages = flattenChronologically(data.pages)
      return messages.length > 0 ? convertMessageHistory(messages) : null
    }, [data])

    return {
      chatHistory,
      isError,
      fetchNextPage,
      hasNextPage,
      isFetchingNextPage,
      isMessageLoading: isLoading,
    }
  }

  const useSyncActiveConversation = (conversationId: string) => {
    const { dispatch } = useConversationActions()
    useEffect(() => {
      dispatch({ type: ConversationActionType.SetCurrentConversationID, id: conversationId })
    }, [dispatch, conversationId])
  }

  const defaultType = resolveSessionType(searchParams)
  const initialQuery = useConsumePendingQuery()
  const enabled = !initialQuery

  const { conversation, isError: isConversationError } = useConversationMeta(
    conversationId,
    defaultType,
    enabled
  )

  const {
    chatHistory,
    isError: isMessageError,
    ...pagination
  } = useMessageHistory(conversationId, enabled)

  useSyncActiveConversation(conversationId)

  return {
    conversation,
    chatHistory,
    initialQuery,
    isConversationError,
    isMessageError,
    ...pagination,
  }
}
