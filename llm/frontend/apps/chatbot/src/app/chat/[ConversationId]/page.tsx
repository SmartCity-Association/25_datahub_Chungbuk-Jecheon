import { headers } from 'next/headers'

import { dehydrate, HydrationBoundary, QueryClient } from '@tanstack/react-query'

import { serverApiClient } from 'chat-sdk/http/server-client'
import type { ConversationResponse } from 'chat-sdk/types/conversation'
import type { MessageListResponse } from 'chat-sdk/types/message'

import ChatConversationClient from './conversation-client'

export default async function ChatConversationPage({
  params,
}: {
  params: { ConversationId: string }
}) {
  const conversationId = params.ConversationId
  const authorization = headers().get('authorization') ?? undefined
  const queryClient = new QueryClient()

  try {
    const [conversation, messages] = await Promise.all([
      serverApiClient
        .get<ConversationResponse>(`/conversations/${conversationId}`, authorization)
        .then((response) => response.data),
      serverApiClient
        .get<MessageListResponse>(`/messages/${conversationId}?page=1&size=20`, authorization)
        .then((response) => response.data),
    ])

    queryClient.setQueryData(['conversation', conversationId], conversation)
    queryClient.setQueryData(['messages', conversationId], {
      pages: [messages],
      pageParams: [1],
    })
  } catch {
    // 기존 client error UI와 재시도 경로를 유지한다.
  }

  return (
    <HydrationBoundary state={dehydrate(queryClient)}>
      <ChatConversationClient conversationId={conversationId} />
    </HydrationBoundary>
  )
}
