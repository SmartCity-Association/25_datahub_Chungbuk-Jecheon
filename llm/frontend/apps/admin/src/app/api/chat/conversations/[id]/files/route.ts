import { NextRequest } from 'next/server'

import { getChatApiUrl, jsonResponse, resolveAdminToken, unauthorizedResponse } from '../../../shared'

export const runtime = 'nodejs'

/**
 * POST /api/chat/conversations/{id}/files
 *
 * chat-api `POST /conversations/{id}/files` 프록시(대화 첨부 업로드, 202 + job_id).
 * multipart 그대로 전달한다 — 필드명은 `files`이며 여러 개를 한 번에 보낼 수 있다.
 * 파일 수·용량 한도(기본 5개 / 30MB)와 대화 소유권은 서버가 검사한다.
 */
export async function POST(req: NextRequest, { params }: { params: { id: string } }) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const conversationId = params.id
  if (!conversationId) return jsonResponse(400, '대화 ID가 필요합니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  let form: FormData
  try {
    form = await req.formData()
  } catch {
    return jsonResponse(400, '업로드 파일을 읽을 수 없습니다.')
  }

  let backendResponse: Response
  try {
    // Content-Type은 지정하지 않는다 — fetch가 boundary를 포함해 다시 만든다.
    backendResponse = await fetch(`${baseUrl}/conversations/${conversationId}/files`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: form,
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
 * GET /api/chat/conversations/{id}/files
 *
 * chat-api `GET /conversations/{id}/files` 프록시(삭제되지 않은 첨부 목록).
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
    backendResponse = await fetch(`${baseUrl}/conversations/${conversationId}/files`, {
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
