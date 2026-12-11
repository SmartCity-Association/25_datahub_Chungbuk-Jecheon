import type { ChatReadinessResponse } from 'chat-sdk/types/readiness'

export interface ChatReadinessApiInterface {
  /** GET /health/readiness */
  getReadiness(): Promise<ChatReadinessResponse>
}
