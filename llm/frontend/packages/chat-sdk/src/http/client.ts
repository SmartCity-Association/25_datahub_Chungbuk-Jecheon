import axios, { isAxiosError, type InternalAxiosRequestConfig } from 'axios'

import { chatPaths } from 'chat-sdk/config/chat-paths'
import { getChatSdkConfig } from 'chat-sdk/config/chat-sdk-config'
import { ErrorCode } from 'chat-sdk/errors/error-code'

export const apiClient = axios.create({
  timeout: 1000 * 60 * 10,
})

// baseURL 은 config 주입 이후에만 알 수 있으므로 요청 시점에 지연 설정한다.
apiClient.interceptors.request.use((config) => {
  if (!config.baseURL) config.baseURL = chatPaths.chat()
  return config
})

type RetryableConfig = InternalAxiosRequestConfig & { _retry?: boolean }

async function resetSession() {
  await getChatSdkConfig().onSessionReset()
}

// 파일 리소스(conversations/.../files/...) 404는 세션 만료가 아닌 리소스 오류이므로 세션 리셋 제외
function isFileResourceUrl(url: string | undefined): boolean {
  return !!url && /\/conversations\/[^/]+\/files\//.test(url)
}

function isReadinessUrl(url: string | undefined): boolean {
  return url === '/health/readiness' || url?.endsWith('/health/readiness') === true
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    if (!isAxiosError(error)) {
      return Promise.reject(error)
    }

    const { showErrorToast } = getChatSdkConfig()

    if (!error.response) {
      showErrorToast(ErrorCode.COMMON_NETWORK_ERROR)
      return Promise.reject(error)
    }

    if (!error.config) {
      return Promise.reject(error)
    }

    const { status } = error.response
    const originalConfig = error.config as RetryableConfig

    /**
     * 타인소유, 토큰 만료 구분 없이 404 -> cleanup 후 /chat 리다이렉팅, middleware에서 토큰 재발급
     * 단, 파일 리소스 404는 세션과 무관하므로 제외
     */
    if ((status === 401 || status === 404) && !originalConfig._retry) {
      if (status === 404 && isFileResourceUrl(originalConfig.url)) {
        return Promise.reject(error)
      }
      await resetSession()
      return Promise.reject(error)
    }

    // 403, 5xx — toast 알림
    // (인라인 에러 UI가 이미 있는 영역은 중복 방지를 위해 toast 생략 가능)
    if (status === 403) showErrorToast(ErrorCode.COMMON_PERMISSION_DENIED)

    if (status >= 500 && !isReadinessUrl(originalConfig.url)) {
      showErrorToast(ErrorCode.CHAT_SERVER_UNAVAILABLE)
    }
    return Promise.reject(error)
  }
)
