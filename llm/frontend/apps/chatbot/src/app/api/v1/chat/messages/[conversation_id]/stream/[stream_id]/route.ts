import { NextRequest } from 'next/server'

import { getChatApiUrl } from 'chat-sdk/http/chat-api-url'
import { ErrorCode, getErrorMessage } from '@/shared/errors'

export const runtime = 'nodejs'

/**
 * GET /api/v1/chat/messages/{conversation_id}/stream/{stream_id}
 * stream resume proxy
 */
export async function GET(
  req: NextRequest,
  {
    params,
  }: {
    params: Promise<{ conversation_id: string; stream_id: string }>
  }
) {
  const { conversation_id, stream_id } = await params
  const lastEventId = req.headers.get('last-event-id')

  const backendUrl = getChatApiUrl()
  if (!backendUrl) {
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

  const targetUrl = `${backendUrl}/messages/${conversation_id}/stream/${stream_id}`
  const authHeader = req.headers.get('Authorization') ?? ''

  const headers: Record<string, string> = {
    ...(authHeader ? { Authorization: authHeader } : {}),
  }

  // Last-Event-ID 헤더가 있으면 백엔드로 전달
  if (lastEventId) {
    headers['Last-Event-ID'] = lastEventId
  }

  try {
    const backendResponse = await fetch(targetUrl, {
      method: 'GET',
      headers,
    })

    // 백엔드의 스트림 응답(ReadableStream)을 그대로 브라우저로 반환
    return new Response(backendResponse.body, {
      status: backendResponse.status,
      headers: {
        'Content-Type': backendResponse.headers.get('Content-Type') ?? 'text/event-stream',
        'Cache-Control': 'no-cache',
        Connection: 'keep-alive',
      },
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
}
