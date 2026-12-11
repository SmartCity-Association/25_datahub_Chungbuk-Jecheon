import { NextRequest } from 'next/server'

import { splitTokenEnvelope } from '@/auth/lib/token-envelope'
import { getChatApiUrl } from 'chat-sdk/http/chat-api-url'
import {
  ErrorCode,
  ERROR_MESSAGES,
  getErrorMessage,
  isErrorCode,
  type ErrorCodeType,
} from '@/shared/errors'

export const runtime = 'nodejs'

const SERVER_UNAVAILABLE_STATUSES = new Set([500, 502, 503])

function getFallbackErrorCode(status: number): ErrorCodeType {
  return SERVER_UNAVAILABLE_STATUSES.has(status)
    ? ErrorCode.CHAT_SERVER_UNAVAILABLE
    : ErrorCode.CHAT_UNKNOWN
}

function isKnownErrorCode(code: unknown): code is ErrorCodeType {
  return isErrorCode(code)
}

/**
 * POST /api/v1/chat/stream
 *
 * 클라이언트 → Next.js BFF → 백엔드 SSE 프록시

 * 쿠키에 저장된 access_token을 읽어 Authorization 헤더로 백엔드에 전달하고,
 * 백엔드의 SSE 응답을 그대로 클라이언트로 스트리밍
 * Body: { conversationId: string; query: string; files?: any[] }
 */
export async function POST(req: NextRequest) {
  const { conversationId, query, files } = await req.json()
  const accessToken = req.cookies.get('access_token')?.value
  let bearerToken: string | undefined
  if (accessToken) {
    try {
      bearerToken = splitTokenEnvelope(accessToken).token
    } catch {
      bearerToken = undefined
    }
  }
  const backendBaseUrl = getChatApiUrl()

  if (!backendBaseUrl) {
    return new Response(
      JSON.stringify({
        error: getErrorMessage(ErrorCode.CHAT_SERVER_UNAVAILABLE).description,
        error_code: ErrorCode.CHAT_SERVER_UNAVAILABLE,
      }),
      {
        status: 500,
        headers: { 'Content-Type': 'application/json' },
      }
    )
  }

  if (!conversationId || !query) {
    return new Response(
      JSON.stringify({
        error: getErrorMessage(ErrorCode.CHAT_UNKNOWN).description,
        error_code: ErrorCode.CHAT_UNKNOWN,
      }),
      {
        status: 400,
        headers: { 'Content-Type': 'application/json' },
      }
    )
  }

  const backendUrl = `${backendBaseUrl}/messages/${conversationId}`

  let backendResponse: Response
  try {
    backendResponse = await fetch(backendUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(bearerToken ? { Authorization: `Bearer ${bearerToken}` } : {}),
      },
      body: JSON.stringify({
        content: query,
        stream: true,
        // 워커가 RAG/NL2SQL/general 의도를 분류하도록 요청한다.
        is_rag: true,
        files: files ?? null,
      }),
    })
  } catch {
    return new Response(
      JSON.stringify({
        error: getErrorMessage(ErrorCode.CHAT_SERVER_UNAVAILABLE).description,
        error_code: ErrorCode.CHAT_SERVER_UNAVAILABLE,
      }),
      {
        status: 502,
        headers: { 'Content-Type': 'application/json' },
      }
    )
  }

  if (!backendResponse.ok || !backendResponse.body) {
    const errorData = await backendResponse.json().catch(() => ({}))
    const fallbackErrorCode = getFallbackErrorCode(backendResponse.status)
    const backendErrorCode =
      typeof errorData.error_code === 'string'
        ? errorData.error_code
        : typeof errorData.code === 'string'
          ? errorData.code
          : null
    const errorCode = backendErrorCode || fallbackErrorCode
    const messageCode = isKnownErrorCode(errorCode) ? errorCode : fallbackErrorCode

    return new Response(
      JSON.stringify({
        error:
          ERROR_MESSAGES[messageCode].description ??
          ERROR_MESSAGES[ErrorCode.CHAT_UNKNOWN].description,
        error_code: errorCode,
      }),
      {
        status: backendResponse.status,
        headers: { 'Content-Type': 'application/json' },
      }
    )
  }

  return new Response(backendResponse.body, {
    headers: {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      Connection: 'keep-alive',
    },
  })
}
