import { isAxiosError } from 'axios'
import stringify from 'json-stringify-safe'
import isError from 'lodash/isError'
import z from 'zod'

import {
  ErrorCode,
  ERROR_MESSAGES,
  getErrorMessageOrFallback,
  isErrorCode,
  resolveError,
  type ErrorMessageDefinition,
} from '@/shared/errors'
import { isServiceError } from '@/shared/utils/service-util'

export const isZodError = (error: unknown): error is z.ZodError => {
  return error instanceof z.ZodError
}

export const formatError = (error: unknown): string => {
  if (isServiceError(error)) {
    return `${error.status} | ${error.message || '-'}`
  }

  if (isZodError(error)) {
    return `${error.type} | ${error.name} | ${error.message || '-'} | ${error.stack || '-'}`
  }

  if (isAxiosError(error)) {
    return stringify(
      {
        baseUrl: error.config?.baseURL,
        url: error.config?.url,
        code: error.code,
        message: error.message,
        status: error.status,
        statusText: error.response?.statusText,
      },
      null,
      2
    )
  }

  if (isError(error)) {
    return `${error.name} | ${error.message || '-'}`
  }

  if (typeof error === 'object') {
    return String(error)
  }

  return String(error)
}

export const getErrorConfig = (code: number | string): ErrorMessageDefinition | undefined => {
  return isErrorCode(code) ? ERROR_MESSAGES[code] : undefined
}

export const isCriticalError = (code: number | string): boolean => {
  const error = getErrorConfig(code)

  return !!error && (error.isCritical ?? false)
}

export type ParsedApiError = {
  message: string
  error_code?: string
  status?: number
}

export const parseApiError = (error: unknown): ParsedApiError => {
  const resolved = resolveError(error, ErrorCode.COMMON_UNKNOWN)
  const message = getErrorMessageOrFallback(resolved.code).description

  return {
    message,
    error_code: resolved.code,
    status: resolved.status,
  }
}
