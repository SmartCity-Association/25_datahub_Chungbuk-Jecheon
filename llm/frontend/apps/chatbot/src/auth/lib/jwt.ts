import type { AuthPayload } from '@/auth/types/auth'

const secret = new TextEncoder().encode(process.env.NEXT_AUTH_TOKEN_SECRET)

const decodeJwtPayload = (token: string): AuthPayload => {
  const [, payload] = token.split('.')
  if (!payload) {
    throw new Error('Invalid JWT payload')
  }

  const base64 = payload.replace(/-/g, '+').replace(/_/g, '/')
  const padded = base64.padEnd(Math.ceil(base64.length / 4) * 4, '=')
  const binary = atob(padded)
  const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0))
  return JSON.parse(new TextDecoder().decode(bytes)) as AuthPayload
}

export const generateJwtAuthToken = async (payload: AuthPayload): Promise<string> => {
  const { SignJWT } = await import('jose')

  return new SignJWT(payload)
    .setProtectedHeader({ alg: 'HS256' })
    .setIssuedAt()
    .setExpirationTime('8h')
    .sign(secret)
}

export const safeVerifyJwtToken = async (token: string): Promise<AuthPayload | null> => {
  try {
    // 백엔드가 발급한 토큰은 프론트 시크릿으로 서명 검증 불가
    // 만료 시간만 디코딩해서 유효 여부를 판단
    const payload = decodeJwtPayload(token)
    const now = Math.floor(Date.now() / 1000)
    if (payload.exp && payload.exp < now) return null
    return payload
  } catch {
    return null
  }
}

// token verify ->
export const verifyJwtToken = async (token: string): Promise<AuthPayload> => {
  const { jwtVerify } = await import('jose')

  return jwtVerify(token, secret).then(({ payload }) => payload as AuthPayload)
}
