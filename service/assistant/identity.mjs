import { createHash } from 'node:crypto'

export class AssistantIdentityError extends Error {
  constructor(status, code, message) { super(message); this.status = status; this.code = code }
}

const anonymous = () => ({ key: 'public', accessToken: null, permissions: [], expiresAt: Infinity })
const unavailable = () => new AssistantIdentityError(503, 'identity_unavailable', '로그인 상태를 확인할 수 없습니다.')

export function createIdentityResolver({ identityUrl = '', identityKey = '', identityTimeoutMs = 10000 }) {
  if (identityUrl) {
    const url = new URL(identityUrl)
    if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash || url.pathname !== '/') {
      throw new Error('ASSISTANT_IDENTITY_URL must be an HTTP(S) origin')
    }
    identityUrl = url.origin
  }
  return async (req, signal) => {
    const cookies = (req.headers.cookie || '').split(';').map(value => value.trim()).filter(value => value.startsWith('PORTAL_SESSION='))
    if (cookies.length !== 1 || !/^PORTAL_SESSION=[A-Za-z0-9_.-]{16,160}$/.test(cookies[0])) return anonymous()
    if (!identityUrl || identityKey.length < 32) throw unavailable()
    let identity
    try {
      const response = await fetch(identityUrl + '/internal/assistant-session', {
        method: 'POST', redirect: 'error', signal: AbortSignal.any([signal, AbortSignal.timeout(identityTimeoutMs)]),
        headers: { Cookie: cookies[0], 'X-CB-Internal-Key': identityKey }
      })
      if ([401,403].includes(response.status)) { await response.body?.cancel(); return anonymous() }
      if (!response.ok) { await response.body?.cancel(); throw unavailable() }
      identity = await response.json()
    } catch { throw unavailable() }
    if (typeof identity?.sessionId !== 'string' || typeof identity.userId !== 'string'
        || !Array.isArray(identity.permissions) || identity.permissions.some(value => typeof value !== 'string')
        || typeof identity.accessToken !== 'string' || !/^[A-Za-z0-9._~-]{1,16384}$/.test(identity.accessToken)
        || !Number.isFinite(identity.expiresAt) || identity.expiresAt <= Date.now()) throw unavailable()
    if (!identity.permissions.includes('admin.access')) return anonymous()
    const key = createHash('sha256').update(JSON.stringify([identity.sessionId, identity.userId, [...identity.permissions].sort()])).digest('hex')
    return { key, accessToken: identity.accessToken, permissions: identity.permissions, expiresAt: identity.expiresAt }
  }
}
