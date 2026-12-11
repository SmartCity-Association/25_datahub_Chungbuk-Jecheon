import { NextRequest } from 'next/server'

import { getChatApiUrl, jsonResponse, resolveAdminToken, unauthorizedResponse } from '../../shared'

export const runtime = 'nodejs'

/**
 * GET /api/chat/conversations/{id}
 *
 * chat-api `GET /conversations/{id}` 프록시(대화 단건 조회). 세션 정보 패널이 쓴다.
 * 타인 소유·미존재 모두 404다.
 */
export async function GET(req: NextRequest, { params }: { params: { id: string } }) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const conversationId = params.id
  if (!conversationId) return jsonResponse(400, '대화 ID가 필요합니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  let backendResponse: Response
  try {
    backendResponse = await fetch(`${baseUrl}/conversations/${conversationId}`, {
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

/**
 * PUT /api/chat/conversations/{id}
 *
 * chat-api `PUT /conversations/{id}` 프록시(대화 제목 수정). 관리자 토큰을 Bearer로 전달한다.
 * 타인 소유 대화는 chat-api가 404로 응답한다(존재 여부를 노출하지 않는 단일 처리).
 */
export async function PUT(req: NextRequest, { params }: { params: { id: string } }) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const conversationId = params.id
  if (!conversationId) return jsonResponse(400, '대화 ID가 필요합니다.')

  const body = await req.json().catch(() => null)
  const title = typeof (body as { title?: unknown })?.title === 'string' ? (body as { title: string }).title : ''
  if (!title.trim()) return jsonResponse(400, '제목이 필요합니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  let backendResponse: Response
  try {
    backendResponse = await fetch(`${baseUrl}/conversations/${conversationId}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ title: title.trim() }),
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

/**
 * DELETE /api/chat/conversations/{id}
 *
 * chat-api `DELETE /conversations/{id}` 프록시(대화 삭제, 204).
 */
export async function DELETE(req: NextRequest, { params }: { params: { id: string } }) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const conversationId = params.id
  if (!conversationId) return jsonResponse(400, '대화 ID가 필요합니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  let backendResponse: Response
  try {
    backendResponse = await fetch(`${baseUrl}/conversations/${conversationId}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    })
  } catch {
    return jsonResponse(502, 'chat-api 연결에 실패했습니다.')
  }

  return new Response(null, { status: backendResponse.status })
}
