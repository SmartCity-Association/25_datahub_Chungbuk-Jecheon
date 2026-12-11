export const CHAT_READINESS_STATUS = ['ready', 'deploying', 'unavailable', 'unknown'] as const

export type ChatReadinessStatus = (typeof CHAT_READINESS_STATUS)[number]

export const ChatReadinessStatus = {
  READY: 'ready',
  DEPLOYING: 'deploying',
  UNAVAILABLE: 'unavailable',
  UNKNOWN: 'unknown',
} as const satisfies Record<string, ChatReadinessStatus>

export type ChatReadinessResponse = {
  status: ChatReadinessStatus
  message: string
}

export type ChatReadinessViewStatus = ChatReadinessStatus | 'loading' | 'network_error'

export function isChatReadinessStatus(value: unknown): value is ChatReadinessStatus {
  return typeof value === 'string' && CHAT_READINESS_STATUS.includes(value as ChatReadinessStatus)
}
