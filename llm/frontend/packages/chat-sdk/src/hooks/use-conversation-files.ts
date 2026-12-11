'use client'

import { useQuery } from '@tanstack/react-query'

import { chatService } from 'chat-sdk/services'

export function useConversationFiles(conversationId?: string) {
  return useQuery({
    queryKey: ['conversation-files', conversationId],
    queryFn: () => chatService.listConversationFiles(conversationId!),
    enabled: !!conversationId,
    staleTime: 0,
  })
}
