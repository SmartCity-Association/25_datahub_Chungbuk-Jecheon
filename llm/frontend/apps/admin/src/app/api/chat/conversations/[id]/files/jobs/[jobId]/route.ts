import { NextRequest } from 'next/server'

import {
  getChatApiUrl,
  jsonResponse,
  resolveAdminToken,
  unauthorizedResponse,
} from '../../../../../shared'

export const runtime = 'nodejs'

/**
 * GET /api/chat/conversations/{id}/files/jobs/{jobId}
 *
 * chat-api `GET /conversations/{id}/files/jobs/{job_id}` 프록시(첨부 인제스트 작업 상태).
 * 업로드가 202로 돌려준 job_id를 종료 상태(completed/failed)까지 폴링한다.
 */
export async function GET(
  req: NextRequest,
  { params }: { params: { id: string; jobId: string } }
) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const { id: conversationId, jobId } = params
  if (!conversationId || !jobId) return jsonResponse(400, '대화 ID와 작업 ID가 필요합니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  let backendResponse: Response
  try {
    backendResponse = await fetch(
      `${baseUrl}/conversations/${conversationId}/files/jobs/${jobId}`,
      {
        headers: { Authorization: `Bearer ${token}` },
      }
    )
  } catch {
    return jsonResponse(502, 'chat-api 연결에 실패했습니다.')
  }

  const bodyText = await backendResponse.text()
  return new Response(bodyText, {
    status: backendResponse.status,
    headers: { 'Content-Type': 'application/json' },
  })
}
