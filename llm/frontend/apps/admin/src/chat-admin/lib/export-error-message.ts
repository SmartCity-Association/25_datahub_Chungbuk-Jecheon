/**
 * 대화 내보내기 실패 문구.
 *
 * 이전에는 `throw new Error(String(response.status))`로 던져 토스트에 `401` 같은 숫자가
 * 그대로 떴다. 사용자에게는 의미 없는 값이라 상태코드별 문구로 바꾼다.
 */
export function exportErrorMessage(status: number): string {
  // adminChatFetch가 갱신 후 재시도까지 한 뒤의 401이다. 세션이 끝났다면 이미 로그인 화면으로 이동한다.
  if (status === 401) return '채팅 서버 인증에 실패했습니다. 잠시 후 다시 시도해 주세요.'
  if (status === 403) return '이 대화를 내보낼 권한이 없습니다.'
  if (status === 404) return '대화를 찾을 수 없습니다.'
  return '대화 내보내기에 실패했습니다.'
}
