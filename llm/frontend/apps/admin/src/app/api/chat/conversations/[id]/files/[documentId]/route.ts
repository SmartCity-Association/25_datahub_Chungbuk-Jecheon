import { NextRequest } from 'next/server'

import {
  getChatApiUrl,
  jsonResponse,
  resolveAdminToken,
  unauthorizedResponse,
} from '../../../../shared'

export const runtime = 'nodejs'

/**
 * DELETE /api/chat/conversations/{id}/files/{documentId}
 *
 * chat-api `DELETE /conversations/{id}/files/{document_id}` 프록시(202 + 삭제 job_id).
 * 삭제 단위는 대화가 아니라 **문서 하나**다.
 */
export async function DELETE(
  req: NextRequest,
  { params }: { params: { id: string; documentId: string } }
) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')

  const { id: conversationId, documentId } = params
  if (!conversationId || !documentId) return jsonResponse(400, '대화 ID와 문서 ID가 필요합니다.')

  const token = resolveAdminToken(req)
  if (!token) return unauthorizedResponse()

  let backendResponse: Response
  try {
    backendResponse = await fetch(
      `${baseUrl}/conversations/${conversationId}/files/${documentId}`,
      {
        method: 'DELETE',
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
