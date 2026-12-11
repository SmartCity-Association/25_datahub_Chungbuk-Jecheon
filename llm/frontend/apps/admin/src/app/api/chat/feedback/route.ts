import { NextRequest } from 'next/server'

import { getChatApiUrl, jsonResponse, resolveAdminToken, unauthorizedResponse } from '../shared'

export const runtime = 'nodejs'

/**
 * POST /api/chat/feedback
 *
 * chat-api `POST /feedback` 프록시(메시지 피드백). body: { message_id, rating: 'like'|'dislike', comment? }.
 */
export async function POST(req: NextRequest) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const body = await req.json().catch(() => null)
  const messageId = typeof (body as { message_id?: unknown })?.message_id === 'string'
    ? (body as { message_id: string }).message_id
    : ''
  const rating = (body as { rating?: unknown })?.rating
  if (!messageId || (rating !== 'like' && rating !== 'dislike')) {
    return jsonResponse(400, 'message_id와 rating(like|dislike)이 필요합니다.')
  }

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  let backendResponse: Response
  try {
    backendResponse = await fetch(`${baseUrl}/feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ message_id: messageId, rating }),
    })
  } catch {
    return jsonResponse(502, 'chat-api 연결에 실패했습니다.')
  }

  const bodyText = await backendResponse.text()
  return new Response(bodyText, {
    status: backendResponse.status,
    headers: { 'Content-Type': 'application/json' },
  })
}
