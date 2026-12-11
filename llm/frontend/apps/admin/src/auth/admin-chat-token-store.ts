import type { AdminChatToken } from './types'

let currentToken: AdminChatToken | null = null

export const adminChatTokenStore = {
  get(): AdminChatToken | null {
    return currentToken
  },
  set(token: AdminChatToken): void {
    currentToken = token
  },
  clear(): void {
    currentToken = null
  },
  authorizationHeader(): string | null {
    return currentToken ? `Bearer ${currentToken.access_token}` : null
  },
}
