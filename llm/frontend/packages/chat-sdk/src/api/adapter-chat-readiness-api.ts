import { apiClient } from 'chat-sdk/http/client'
import type { ChatReadinessResponse } from 'chat-sdk/types/readiness'
import { isChatReadinessStatus } from 'chat-sdk/types/readiness'

import type { ChatReadinessApiInterface } from './interface-chat-readiness-api'

type RawReadinessResponse = {
  status?: unknown
  message?: unknown
}

export class ChatReadinessApiAdapter implements ChatReadinessApiInterface {
  async getReadiness(): Promise<ChatReadinessResponse> {
    const { data } = await apiClient.get<RawReadinessResponse>('/health/readiness')

    if (!isChatReadinessStatus(data?.status)) {
      return {
        status: 'unknown',
        message: 'invalid readiness response',
      }
    }

    return {
      status: data.status,
      message: typeof data.message === 'string' ? data.message : '',
    }
  }
}
