import { isAxiosError } from 'axios'

import { ErrorCode, isErrorCode, type ErrorCode as ErrorCodeType } from 'chat-sdk'

const HTTP_STATUS_ERROR_MAP: Partial<Record<number, ErrorCodeType>> = {
  403: ErrorCode.COMMON_PERMISSION_DENIED,
  410: ErrorCode.CHAT_STREAM_GONE,
  500: ErrorCode.CHAT_SERVER_UNAVAILABLE,
  502: ErrorCode.CHAT_SERVER_UNAVAILABLE,
  503: ErrorCode.CHAT_SERVER_UNAVAILABLE,
}

export type ResolvedError = {
  code: ErrorCodeType
  status?: number
  cause?: unknown
}

export function resolveError(
  error: unknown,
  fallback: ErrorCodeType = ErrorCode.COMMON_UNKNOWN
): ResolvedError {
  if (isAxiosError(error)) {
    const status = error.response?.status
    const backendCode = error.response?.data?.error_code

    if (!error.response) {
      return { code: ErrorCode.COMMON_NETWORK_ERROR, cause: error }
    }

    if (isErrorCode(backendCode)) {
      return { code: backendCode, status, cause: error }
    }

    const statusCode = status ? HTTP_STATUS_ERROR_MAP[status] : null
    if (statusCode) {
      return {
        code: statusCode,
        status,
        cause: error,
      }
    }

    return { code: fallback, status, cause: error }
  }

  return { code: fallback, cause: error }
}

export async function resolveFetchError(
  response: Response,
  fallback: ErrorCodeType
): Promise<ResolvedError> {
  const data = await response.json().catch(() => null)
  const backendCode = data?.error_code

  if (isErrorCode(backendCode)) {
    return {
      code: backendCode,
      status: response.status,
    }
  }

  return {
    code: HTTP_STATUS_ERROR_MAP[response.status] ?? fallback,
    status: response.status,
  }
}

export function resolveErrorCode(
  code: unknown,
  fallback: ErrorCodeType = ErrorCode.COMMON_UNKNOWN
): ErrorCodeType {
  return isErrorCode(code) ? code : fallback
}
