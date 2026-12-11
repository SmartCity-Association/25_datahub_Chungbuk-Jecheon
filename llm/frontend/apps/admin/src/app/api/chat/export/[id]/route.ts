import { NextRequest } from 'next/server'

import { getChatApiUrl, jsonResponse, resolveAdminToken, unauthorizedResponse } from '../../shared'

export const runtime = 'nodejs'

/**
 * GET /api/chat/export/{id}?format=pdf|text
 *
 * chat-api `GET /export/{id}` 프록시(대화 내보내기). 바이너리/텍스트 blob을 그대로 전달한다.
 */
export async function GET(req: NextRequest, { params }: { params: { id: string } }) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const conversationId = params.id
  if (!conversationId) return jsonResponse(400, '대화 ID가 필요합니다.')

  const { searchParams } = new URL(req.url)
  const format = searchParams.get('format') === 'pdf' ? 'pdf' : 'text'

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  let backendResponse: Response
  try {
    backendResponse = await fetch(`${baseUrl}/export/${conversationId}?format=${format}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
  } catch {
    return jsonResponse(502, 'chat-api 연결에 실패했습니다.')
  }

  if (!backendResponse.ok) {
    // 401은 클라이언트가 Refresh 후 재시도할 수 있도록 상태 코드를 보존한다.
    return jsonResponse(backendResponse.status || 502, '대화 내보내기에 실패했습니다.')
  }

  const headers = new Headers()
  const contentType = backendResponse.headers.get('Content-Type')
  if (contentType) headers.set('Content-Type', contentType)
  const disposition = backendResponse.headers.get('Content-Disposition')
  if (disposition) headers.set('Content-Disposition', disposition)

  return new Response(backendResponse.body, { status: backendResponse.status, headers })
}
