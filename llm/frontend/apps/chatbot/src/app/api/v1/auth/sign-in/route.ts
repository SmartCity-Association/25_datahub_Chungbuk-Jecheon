import { NextRequest, NextResponse } from 'next/server'

import { splitTokenEnvelope } from '@/auth/lib/token-envelope'
import { authService } from '@/auth/services'
import { withAuthHeader, applyTokenCookies } from '@/middleware'

export async function POST(request: NextRequest) {
  try {
    const tokens = await authService.signIn()
    const { prefix, token } = splitTokenEnvelope(tokens.access_token)
    if (prefix !== 'anonymous') throw new Error('Invalid anonymous token prefix')
    const response = withAuthHeader(request, token)
    await applyTokenCookies(request, response, tokens)
    return NextResponse.json(tokens)
  } catch {
    return NextResponse.json({ success: false }, { status: 500 })
  }
}
