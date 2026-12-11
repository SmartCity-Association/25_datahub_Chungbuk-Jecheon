import type { TokenResponse } from '@/auth/types/auth'

import { serverApiClient } from 'chat-sdk/http/server-client'

import type { AuthApiInterface } from './auth-api-interface'

export class AuthApiAdapter implements AuthApiInterface {
  async signIn(): Promise<TokenResponse> {
    const { data } = await serverApiClient.post<TokenResponse>('/auth/anonymous')
    return data
  }
}
