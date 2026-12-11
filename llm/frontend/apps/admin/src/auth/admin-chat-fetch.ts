/* global RequestInfo, RequestInit */
// RequestInfo·RequestInit은 TypeScript DOM 타입이라 런타임 전역이 아니다.
// eslint의 no-undef가 이를 모르므로 파일 단위로 알려 준다.

import { ensureAdminChatToken, restoreAdminChatToken } from './admin-chat-token-refresh'
import { adminChatTokenStore } from './admin-chat-token-store'

/**
 * 관리자 챗봇 BFF(`/api/chat/*`) 전용 fetch 래퍼.
 *
 * Access Token은 메모리(adminChatTokenStore)에만 있고 BFF Route Handler는 서버에서 돌기 때문에,
 * 브라우저가 Authorization 헤더로 실어 보내야 BFF가 chat-api로 전달할 수 있다.
 *
 * - 저장된 토큰은 발급 시점에 `{admin_id}-` 접두어가 제거된 순수 JWT다(auth/types.ts splitAdminChatToken).
 *   따라서 여기서 envelope를 다시 분리하면 안 된다.
 * - 401이면 Refresh 후 정확히 1회만 재시도한다(무한 루프 방지).
 * - Refresh 호출은 admin-chat-token-refresh의 single-flight를 거친다. 같은 refresh 토큰이
 *   두 번 나가면 admin-api가 재사용으로 보고 family를 폐기하기 때문이다.
 */

/**
 * 토큰이 아직 없는 것(not-issued)과 갱신에 실패한 것(refresh-failed)은 사용자에게 다른 상황이다.
 * 전자는 화면이 준비되기 전이고 후자는 일시적 오류일 수 있다. 세션이 끝난 경우는
 * restoreAdminChatToken이 로그인 화면으로 보낸다. 문구를 가르려고 사유를 남긴다.
 */
export type AdminChatAuthReason = 'not-issued' | 'refresh-failed'

export class AdminChatAuthError extends Error {
  readonly reason: AdminChatAuthReason

  constructor(
    message = '관리자 채팅 토큰이 없습니다.',
    reason: AdminChatAuthReason = 'not-issued'
  ) {
    super(message)
    this.name = 'AdminChatAuthError'
    this.reason = reason
  }
}

function withAuthorization(init: RequestInit | undefined, authorization: string): RequestInit {
  const headers = new Headers(init?.headers)
  headers.set('Authorization', authorization)
  return { ...init, headers }
}

export async function adminChatFetch(
  input: RequestInfo | URL,
  init?: RequestInit
): Promise<Response> {
  // 발급은 AuthProvider가 로그인 시점에 담당하지만, 화면이 그보다 먼저 뜨는 경우가 있다.
  // 그때도 Refresh가 아니라 발급을 탄다. 최초 로그인에는 Refresh Cookie가 아직 없어
  // Refresh를 부르면 401이 확정되기 때문이다. 프로바이더의 발급과는 single-flight로 합쳐진다.
  const authorization = adminChatTokenStore.authorizationHeader() ?? (await ensureAdminChatToken())
  if (!authorization) {
    throw new AdminChatAuthError()
  }

  const response = await fetch(input, withAuthorization(init, authorization))
  if (response.status !== 401) return response

  const refreshed = await restoreAdminChatToken()
  if (!refreshed)
    throw new AdminChatAuthError('관리자 채팅 토큰 갱신에 실패했습니다.', 'refresh-failed')

  // 재시도는 여기 한 번뿐이다. 이 응답이 또 401이어도 그대로 돌려준다.
  // 방금 받은 토큰이 거절된 것이라 세션 만료가 아니고, 다시 로그인해도 해결되지 않는다.
  return fetch(input, withAuthorization(init, refreshed))
}
