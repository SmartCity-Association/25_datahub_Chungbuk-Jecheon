import { NextRequest } from 'next/server'

export function getChatApiUrl(): string | null {
  const url = process.env.CHAT_API_URL?.trim().replace(/\/+$/, '')
  return url || null
}

/**
 * 브라우저가 실어 보낸 관리자 토큰을 꺼낸다.
 *
 * admin 앱의 챗봇 BFF는 토큰을 스스로 발급하지 않는다. Access Token은 브라우저 메모리
 * (`auth/admin-chat-token-store.ts`)에만 있고, 이 Route Handler는 서버에서 돌기 때문에
 * 직접 읽을 방법이 없다. 발급·갱신은 `/api/chat/auth/*`(admin-api)가 담당하고, 여기서는
 * 받은 Authorization 헤더를 chat-api로 그대로 전달하기만 한다.
 *
 * 저장소의 토큰은 발급 시점에 `{admin_id}-` 접두어가 제거된 순수 JWT이므로
 * (`auth/types.ts`의 `splitAdminChatToken`) 여기서 envelope를 다시 분리하면 안 된다.
 *
 * 참고: 익명 토큰 발급(`/auth/anonymous`)은 일반 사용자(chatbot 앱)의 정상 설계이며
 * admin에서만 제거했다.
 */
export function resolveAdminToken(req: NextRequest): string | null {
  const header = req.headers.get('authorization')
  if (!header) return null
  const [scheme, ...rest] = header.split(' ')
  if (scheme.toLowerCase() !== 'bearer') return null
  const token = rest.join(' ').trim()
  return token || null
}

export function jsonResponse(status: number, message: string): Response {
  return new Response(JSON.stringify({ error: message }), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/** 관리자 토큰이 없을 때의 공통 응답. 클라이언트는 401을 받으면 Refresh 후 1회 재시도한다. */
export function unauthorizedResponse(): Response {
  return jsonResponse(401, '관리자 채팅 토큰이 필요합니다.')
}
