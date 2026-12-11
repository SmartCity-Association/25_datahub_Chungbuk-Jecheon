export type ErrorAction =
  | 'redirect_login'
  | 'redirect_forbidden'
  | 'redirect_not_found'
  | 'toast'
  | 'silent'

export interface ErrorHandlerConfig {
  action: ErrorAction
  message?: string // toast 표시 메시지 (없으면 서버 error 필드 사용)
  reloadCsrf?: boolean // CSRF 토큰 재로드 여부
}

export const HTTP_ERROR_CONFIG: Record<number, ErrorHandlerConfig> = {
  400: { action: 'toast' }, // 호출부에서 form 에러 처리 우선
  401: { action: 'redirect_login' },
  403: { action: 'redirect_forbidden', message: '권한이 없습니다.' }, // CSRF 403은 client.ts에서 별도 분기
  404: { action: 'redirect_not_found' },
  409: { action: 'toast' }, // 서버 detail 메시지 사용
  413: { action: 'toast', message: '업로드 가능한 파일 크기를 초과했습니다.' },
  422: { action: 'toast' }, // 호출부에서 form 에러 처리 우선
  500: { action: 'toast', message: '서버 오류가 발생했습니다.' },
  502: { action: 'toast', message: '외부 서비스에 일시적인 문제가 발생했습니다.' },
}
