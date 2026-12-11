import { NextRequest } from 'next/server'

import { getChatApiUrl, jsonResponse, resolveAdminToken, unauthorizedResponse } from '../../../shared'

export const runtime = 'nodejs'

/**
 * GET /api/chat/conversations/{id}/messages?page&size
 *
 * chat-api `GET /messages/{id}` 프록시(과거 메시지 조회). 관리자 토큰을 Bearer로 전달한다.
 * 응답 스키마(MessageListResponse)의 UIMessage 매핑은 클라이언트 훅에서 수행한다.
 */
export async function GET(req: NextRequest, { params }: { params: { id: string } }) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const conversationId = params.id
  if (!conversationId) return jsonResponse(400, '대화 ID가 필요합니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  const { searchParams } = new URL(req.url)
  const query = searchParams.toString()
  const url = query
    ? `${baseUrl}/messages/${conversationId}?${query}`
    : `${baseUrl}/messages/${conversationId}`

  let backendResponse: Response
  try {
    backendResponse = await fetch(url, {
      headers: { Authorization: `Bearer ${token}` },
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
