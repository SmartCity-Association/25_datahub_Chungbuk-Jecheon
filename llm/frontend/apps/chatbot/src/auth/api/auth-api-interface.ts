import { TokenResponse } from '@/auth/types/auth'

export interface AuthApiInterface {
  /** POST /auth/anonymous — 익명 토큰 발급 */
  signIn(): Promise<TokenResponse>
}
