import { getChatApiUrl } from './chat-api-url'

type ServerApiResponse<T> = {
  data: T
}

async function request<T>(path: string, init: RequestInit): Promise<ServerApiResponse<T>> {
  const baseURL = getChatApiUrl()
  if (!baseURL) throw new Error('CHAT_API_URL is not configured')

  const response = await fetch(`${baseURL}${path}`, {
    ...init,
    cache: 'no-store',
  })
  const data = await response.json()
  if (!response.ok) throw new Error(`Chat API request failed: ${response.status}`)
  return { data: data as T }
}

// 서버 전용 클라이언트: middleware와 route handler에서 모두 안전한 fetch 기반 호출
export const serverApiClient = {
  async get<T>(path: string, authorization?: string): Promise<ServerApiResponse<T>> {
    return request<T>(path, {
      method: 'GET',
      headers: authorization ? { Authorization: authorization } : undefined,
    })
  },
  async post<T>(path: string, body?: unknown): Promise<ServerApiResponse<T>> {
    const requestInit: RequestInit = {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
    }
    if (typeof body !== 'undefined') {
      requestInit.body = JSON.stringify(body)
    }

    return request<T>(path, requestInit)
  },
}
