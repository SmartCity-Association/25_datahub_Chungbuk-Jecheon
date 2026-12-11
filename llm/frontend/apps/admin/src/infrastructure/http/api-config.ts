export const API_CONFIG = {
  BASE_URL: process.env.NEXT_PUBLIC_API_BASE_URL ?? '/api/admin',

  // 쿠키/헤더명 — backend/admin-api/app/config.py 기준
  SESSION_COOKIE: 'admin_session',
  CSRF_COOKIE: 'admin_csrf',
  CSRF_HEADER: 'X-CSRF-Token',

  // 세션 TTL — backend 기본값 8시간(28800s), FE는 참고용
  SESSION_TTL_MS: 8 * 60 * 60 * 1000,

  // job polling
  JOB_POLL_INTERVAL_MS: 3000, // 권장 2~3초
  JOB_POLL_MAX_ATTEMPTS: 100, // 5분 상한

  // 페이지 기본값
  DEFAULT_PAGE_SIZE: 20,

  // axios 타임아웃
  REQUEST_TIMEOUT_MS: 30000,
} as const

// unsafe HTTP method 목록 (CSRF 헤더 주입 대상)
export const CSRF_UNSAFE_METHODS = new Set(['POST', 'PATCH', 'PUT', 'DELETE'])

// 인터셉터에서 CSRF 403 판별 기준 — backend/security/csrf.py JSONResponse content 기준
export const CSRF_ERROR_DETAIL = 'Invalid CSRF token'
