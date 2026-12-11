type LogContext = Record<string, string | number | boolean | null>

const isDevelopment = process.env.NODE_ENV !== 'production'

export const logger = {
  debug(message: string, context?: LogContext): void {
    if (isDevelopment) console.debug(message, context)
  },
  warn(message: string, context?: LogContext): void {
    if (isDevelopment) console.warn(message, context)
  },
  error(message: string, context?: LogContext): void {
    if (isDevelopment) console.error(message, context)
  },
}
