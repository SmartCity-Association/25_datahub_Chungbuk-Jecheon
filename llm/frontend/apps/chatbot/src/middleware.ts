import { NextRequest, NextResponse } from 'next/server'

import { safeVerifyJwtToken } from '@/auth/lib/jwt-edge'
import { splitTokenEnvelope } from '@/auth/lib/token-envelope'
import { authService } from '@/auth/services'
import { TokenResponse } from '@/auth/types/auth'
import { ErrorCode, getErrorMessage } from '@/shared/errors'

export const runtime = 'nodejs'

export async function middleware(request: NextRequest) {
  if (
    request.nextUrl.pathname.startsWith('/api/auth/') ||
    request.nextUrl.pathname.startsWith('/api/v1/auth/')
  ) {
    return NextResponse.next()
  }
  const accessToken = request.cookies.get('access_token')?.value

  if (!accessToken) {
    return handleSignIn(request)
  }

  if (accessToken) {
    try {
      const { prefix, token } = splitTokenEnvelope(accessToken)
      const payload = await safeVerifyJwtToken(token)
      if (prefix === 'anonymous' && payload) return withAuthHeader(request, token)
    } catch {
      // Invalid cookie is replaced with a fresh anonymous token below.
    }
  }

  // TODO: Refresh token 로직 추가시 구현 필요

  return handleSignIn(request)
}

async function handleSignIn(request: NextRequest): Promise<NextResponse> {
  try {
    const tokens = await authService.signIn()
    const { prefix, token } = splitTokenEnvelope(tokens.access_token)
    if (prefix !== 'anonymous') throw new Error('Invalid anonymous token prefix')
    const response = withAuthHeader(request, token)
    return applyTokenCookies(request, response, tokens)
  } catch {
    // 익명 토큰 발급 자체가 실패하면 인증 서버가 다운된 상태
    // 토큰 없이 요청을 통과시키지 않고 503으로 차단
    return new NextResponse(
      JSON.stringify({
        error: getErrorMessage(ErrorCode.CHAT_SERVER_UNAVAILABLE).description,
        error_code: ErrorCode.CHAT_SERVER_UNAVAILABLE,
      }),
      {
        status: 503,
        headers: { 'Content-Type': 'application/json' },
      }
    )
  }
}

export const withAuthHeader = (request: NextRequest, token: string): NextResponse => {
  const headers = new Headers(request.headers)
  headers.set('Authorization', `Bearer ${token}`)

  return NextResponse.next({ request: { headers } })
}

export const applyTokenCookies = (
  request: NextRequest,
  response: NextResponse,
  tokens: TokenResponse
): NextResponse => {
  const isHttps = request.headers.get('x-forwarded-proto') === 'https'

  response.cookies.set('access_token', tokens.access_token, {
    httpOnly: true,
    secure: isHttps,
    sameSite: 'strict',
    path: '/',
    maxAge: tokens.expires_in || 60 * 60,
  })

  return response
}

export const config = {
  // /api/auth/ 경로를 제외한 모든 요청에 대해 미들웨어 실행.
  // _next 정적 파일, 이미지, favicon 등은 정규식에서 제외되어 최적화됨.
  matcher: ['/((?!_next/static|_next/image|favicon.ico).*)'],
}
