import axios from 'axios'

import { API_CONFIG, CSRF_UNSAFE_METHODS } from '@/infrastructure/http/api-config'
import { apiClient } from '@/infrastructure/http/client'
import { getCookie } from '@/infrastructure/http/csrf'

import { AuthApi } from './interface-auth-api'
import {
  AdminChatToken,
  AdminChatTokenResponseSchema,
  LogoutResponse,
  LogoutSchema,
  Me,
  MeSchema,
  splitAdminChatToken,
} from '../types'

export const chatAuthClient = axios.create({
  baseURL: '/api/chat',
  withCredentials: true,
  timeout: API_CONFIG.REQUEST_TIMEOUT_MS,
})

chatAuthClient.interceptors.request.use((config) => {
  const method = config.method?.toUpperCase() || ''
  if (CSRF_UNSAFE_METHODS.has(method)) {
    const csrfToken = getCookie(API_CONFIG.CSRF_COOKIE)
    if (csrfToken) config.headers[API_CONFIG.CSRF_HEADER] = csrfToken
  }
  return config
})

export class AuthApiAdapter implements AuthApi {
  async getMe(): Promise<Me> {
    const response = await apiClient.get('/auth/me')
    return MeSchema.parse(response.data)
  }

  async logout(): Promise<LogoutResponse> {
    const response = await apiClient.post('/auth/logout')
    return LogoutSchema.parse(response.data)
  }

  async issueAdminChatToken(): Promise<AdminChatToken> {
    const response = await chatAuthClient.post('/auth/admin')
    return splitAdminChatToken(AdminChatTokenResponseSchema.parse(response.data))
  }

  async refreshAdminChatToken(): Promise<AdminChatToken> {
    const response = await chatAuthClient.post('/auth/refresh')
    return splitAdminChatToken(AdminChatTokenResponseSchema.parse(response.data))
  }

  async logoutAdminChat(): Promise<void> {
    await chatAuthClient.post('/auth/logout')
  }
}
