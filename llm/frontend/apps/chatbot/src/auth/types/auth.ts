import type { Role } from 'chat-sdk/types/message'

import type { JWTPayload } from 'jose'

export type AuthPayload = JWTPayload & {
  access_token: string
  token_type: string
  user_id: string
  role: Role
  expires_in: number
}

/** @deprecated Role enum을 직접 사용하세요 (shared/types/message) */
export type AuthRole = Role

/** 서버 토큰 발급 응답 (POST /auth/anonymous) */
export interface TokenResponse {
  access_token: string
  /** @default "bearer" */
  token_type?: 'bearer'
  user_id: string
  role: string
  expires_in: number
}
