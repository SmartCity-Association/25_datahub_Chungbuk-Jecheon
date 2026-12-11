import { toast } from 'sonner'

import { type ErrorCode } from 'chat-sdk'
import { getErrorMessage } from './error-messages'
import { resolveError } from './error-resolver'

export function showErrorToast(code: ErrorCode): void {
  const { title, description } = getErrorMessage(code)

  if (title) {
    toast.error(title, { description })
    return
  }

  toast.error(description)
}

export function showResolvedErrorToast(error: unknown, fallback: ErrorCode): void {
  const { code } = resolveError(error, fallback)
  showErrorToast(code)
}

export function showErrorMessageToast(message: string): void {
  toast.error(message)
}
