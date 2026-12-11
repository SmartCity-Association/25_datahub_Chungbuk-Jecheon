import { NextRequest } from 'next/server'

import { getChatApiUrl, jsonResponse, resolveAdminToken, unauthorizedResponse } from '../shared'

export const runtime = 'nodejs'

/**
 * GET /api/chat/conversations?page&size
 *
 * chat-api `GET /conversations` 프록시. 관리자 토큰을 Bearer로 전달한다.
 * chat-api는 관리자 요청을 토큰의 admin_id로 필터링하므로 본인 대화만 돌아온다.
 */
export async function GET(req: NextRequest) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  const { searchParams } = new URL(req.url)
  const query = searchParams.toString()
  const url = query ? `${baseUrl}/conversations?${query}` : `${baseUrl}/conversations`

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

/**
 * POST /api/chat/conversations
 *
 * chat-api `POST /conversations` 프록시(신규 대화 생성).
 */
export async function POST(req: NextRequest) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  const body = await req.json().catch(() => ({}))

  let backendResponse: Response
  try {
    backendResponse = await fetch(`${baseUrl}/conversations`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(body ?? {}),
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
