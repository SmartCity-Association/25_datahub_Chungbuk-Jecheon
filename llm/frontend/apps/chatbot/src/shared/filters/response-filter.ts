import { IncomingMessage } from 'http'

import { isAxiosError } from 'axios'
import { isError } from 'lodash'
import { formatError as zodFormatError } from 'zod'

import { formatError, isZodError } from '../utils/error-util'
import { extractIncomingHeaders } from '../utils/http-util'
import { isServiceError } from '../utils/service-util'
import { logger } from 'chat-sdk/logging'

import type { NextApiResponse } from 'next'

export function handleResponse(res: NextApiResponse, status = 200, headers = new Headers()) {
  return (data: unknown) => {
    const { req } = res

    const timestamp = new Date().toISOString()
    const endpoint = `${req.method} ${req.url}`

    logger.debug('api_response', { endpoint, status, timestamp })

    if (data instanceof IncomingMessage) {
      const resHeaders = extractIncomingHeaders(data, headers)

      data.pipe(res.setHeaders(resHeaders).status(status))
      return
    }

    res.status(status).json(data)
  }
}

export function handleException(res: NextApiResponse, status = 500) {
  const isProdApp = process.env.APP_VARIANT === 'prod'

  return (error: unknown) => {
    const { req } = res

    const timestamp = new Date().toISOString()
    const endpoint = `${req.method} ${req.url}`

    const errorMessage = formatError(error)
    logger.error('api_request_failed', { endpoint, status, timestamp })

    // service error
    if (isServiceError(error)) {
      res.status(error.status).json({
        message: error.message,
        extra: error.extra,
      })

      return
    }

    // validation error
    if (isZodError(error)) {
      res.status(400).json({
        message: zodFormatError(error),
      })

      return
    }

    if (isAxiosError(error)) {
      res.status(error.status ?? 500).json({
        code: error.code,
        name: error.name,
        message: error.message,
      })
    }

    // prod app: internal error stack trace 비노출
    if (isError(error)) {
      res.status(status).json({
        message: isProdApp ? 'Unknown Error' : errorMessage,
      })

      return
    }

    res.status(status).json({
      message: isProdApp ? 'Unknown Error' : errorMessage,
    })
  }
}
