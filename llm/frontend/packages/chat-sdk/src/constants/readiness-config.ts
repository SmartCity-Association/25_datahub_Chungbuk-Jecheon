import { ChatReadinessStatus } from 'chat-sdk/types/readiness'

export const CHAT_READINESS_QUERY_KEY = ['chat-readiness'] as const

export const CHAT_READINESS_POLLING_MS = {
  ready: 60_000,
  deploying: 10_000,
  unavailable: 30_000,
  unknownFast: 10_000,
  unknownSlow: 30_000,
} as const

export const CHAT_READINESS_FAST_RETRY_LIMIT = 3

export function getReadinessPollingInterval(
  status: ChatReadinessStatus | undefined,
  consecutiveUnknownCount: number
): number {
  switch (status) {
    case ChatReadinessStatus.READY:
      return CHAT_READINESS_POLLING_MS.ready

    case ChatReadinessStatus.DEPLOYING:
      return CHAT_READINESS_POLLING_MS.deploying

    case ChatReadinessStatus.UNAVAILABLE:
      return CHAT_READINESS_POLLING_MS.unavailable

    case ChatReadinessStatus.UNKNOWN:
    default:
      return consecutiveUnknownCount <= CHAT_READINESS_FAST_RETRY_LIMIT
        ? CHAT_READINESS_POLLING_MS.unknownFast
        : CHAT_READINESS_POLLING_MS.unknownSlow
  }
}
