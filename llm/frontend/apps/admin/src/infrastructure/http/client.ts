import axios, { AxiosError } from 'axios'
import { toast } from 'sonner'

import { API_CONFIG, CSRF_ERROR_DETAIL, CSRF_UNSAFE_METHODS } from './api-config'
import { getCookie } from './csrf'
import { HTTP_ERROR_CONFIG } from './error-config'
import { redirectToLogin } from './session-redirect'

export const apiClient = axios.create({
  baseURL: API_CONFIG.BASE_URL,
  withCredentials: true,
  timeout: API_CONFIG.REQUEST_TIMEOUT_MS,
})

apiClient.interceptors.request.use((config) => {
  const method = config.method?.toUpperCase() || ''
  if (CSRF_UNSAFE_METHODS.has(method)) {
    const csrfToken = getCookie(API_CONFIG.CSRF_COOKIE)
    if (csrfToken) {
      config.headers[API_CONFIG.CSRF_HEADER] = csrfToken
    }
  }
  return config
})

// 에러 응답에서 사용자에게 표시할 메시지를 조합한다.
// request_id 가 있으면 운영 추적용으로 함께 표시한다.
function buildErrorMessage(data: any, fallback: string): string {
  const message: string = data?.message || data?.error || fallback
  const requestId: string | undefined = data?.request_id
  return requestId ? `${message} (요청 ID: ${requestId})` : message
}

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (!error.response) {
      const msg =
        error.code === 'ECONNABORTED'
          ? '요청 시간이 초과되었습니다. 다시 시도해 주세요.'
          : '네트워크 오류가 발생했습니다. 연결을 확인해 주세요.'
      toast.error(msg)
      return Promise.reject(error)
    }

    const { status, data } = error.response
    const errorData = data as any
    const errorConfig = HTTP_ERROR_CONFIG[status]

    if (status === 401) {
      redirectToLogin()
      return Promise.reject(error)
    }

    if (status === 403) {
      if (errorData?.detail === CSRF_ERROR_DETAIL) {
        // CSRF 토큰 오류: toast만 표시, 라우팅 없음
        toast.error('요청이 거부되었습니다')
      } else {
        // 권한 403: 컴포넌트 이벤트 리스너가 /forbidden 으로 라우팅
        const msg = buildErrorMessage(errorData, errorConfig?.message || '권한이 없습니다.')
        toast.error(msg)
        window.dispatchEvent(new CustomEvent('auth:forbidden'))
      }
      return Promise.reject(error)
    }

    if (status === 404) {
      return Promise.reject(error)
    }

    if (status === 409) {
      toast.error(buildErrorMessage(errorData, '요청을 처리할 수 없습니다'))
      return Promise.reject(error)
    }

    if (status === 413) {
      toast.error(errorData?.detail || '업로드 가능한 파일 크기를 초과했습니다.')
      return Promise.reject(error)
    }

    if (status === 400 || status === 422) {
      // 호출부에서 form 에러로 처리
      return Promise.reject(error)
    }

    if (errorConfig?.action === 'toast') {
      toast.error(
        buildErrorMessage(errorData, errorConfig.message || '알 수 없는 오류가 발생했습니다')
      )
    }

    return Promise.reject(error)
  }
)
