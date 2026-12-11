import { queryClient } from '@/shared/lib/query-client'

let isRedirecting = false

/**
 * 관리자 세션이 끝났을 때의 공통 처리. 세션은 8시간 절대 만료이고 연장 API가 없어 재로그인만 가능하다.
 *
 * 전체 페이지 이동이라 메모리의 채팅 토큰도 함께 사라진다. 서버 세션은 이미 없으므로 /auth/logout은 부르지 않는다.
 * 401이 동시에 여러 개 와도 이동은 한 번만 한다.
 */
export function redirectToLogin(): void {
  if (isRedirecting) return
  isRedirecting = true
  queryClient.clear()
  // (auth)/login 화면으로 이동 — Next.js /login 라우트
  window.location.href = '/login'
}
