import { ChatApiAdapter } from 'chat-sdk/api/adapter-chat-api'
import { ChatReadinessApiAdapter } from 'chat-sdk/api/adapter-chat-readiness-api'

export const chatService = new ChatApiAdapter()
export const chatReadinessService = new ChatReadinessApiAdapter()
