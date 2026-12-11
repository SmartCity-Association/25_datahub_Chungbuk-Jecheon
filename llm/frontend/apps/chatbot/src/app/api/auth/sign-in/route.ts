import { NextRequest, NextResponse } from 'next/server'

import { authService } from '@/auth/services'

export async function POST(_req: NextRequest) {
  try {
    const tokens = await authService.signIn()
    const isHttps = _req.headers.get('x-forwarded-proto') === 'https'

    const response = NextResponse.json({ success: true })

    response.cookies.set('access_token', tokens.access_token, {
      httpOnly: true,
      secure: isHttps,
      sameSite: 'strict',
      path: '/',
      maxAge: tokens.expires_in || 60 * 60,
    })

    return response
  } catch {
    return NextResponse.json({ success: false }, { status: 500 })
  }
}
