import type { AuthPayload } from '@/auth/types/auth'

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

export const safeVerifyJwtToken = async (token: string): Promise<AuthPayload | null> => {
  try {
    const payload = decodeJwtPayload(token)
    const now = Math.floor(Date.now() / 1000)
    if (payload.exp && payload.exp < now) return null
    return payload
  } catch {
    return null
  }
}
