import { ApiError } from './api-error.mjs'
import { renderReport } from './dashboard-report.mjs'

export async function serveReport(req, res, service, { identityUrl, readJson, signal }) {
  const cookies = (req.headers.cookie || '').split(';').map(c => c.trim()).filter(c => c.startsWith('PORTAL_SESSION='))
  if (cookies.length !== 1 || !/^PORTAL_SESSION=[A-Za-z0-9_.-]{16,160}$/.test(cookies[0]))
    throw new ApiError(401, 'login_required', '로그인이 필요합니다.')
  const headers = { Cookie: cookies[0] }
  if (req.method === 'POST') headers['X-CSRF-TOKEN'] = req.headers['x-csrf-token'] || ''
  let response
  try {
    response = await fetch(new URL('/api/auth/report-access/' + service, identityUrl), {
      method: req.method, headers, redirect: 'error', signal: AbortSignal.any([signal, AbortSignal.timeout(10000)]),
    })
  } catch {
    throw new ApiError(503, 'identity_unavailable', '로그인 상태를 확인할 수 없습니다.')
  }
  if (!response.ok) {
    await response.body?.cancel()
    const status = [401, 403].includes(response.status) ? response.status : 503
    throw new ApiError(status, 'report_access_failed', '보고서 출력 권한을 확인해 주세요.')
  }
  if (req.method === 'GET') {
    await response.body?.cancel()
    res.writeHead(204, { 'Cache-Control': 'no-store' }).end()
    return
  }
  const { name } = await response.json()
  const snapshot = await readJson(req, 2 * 1024 * 1024)
  const html = renderReport(service, snapshot, { name })
  res.writeHead(200, {
    'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'; base-uri 'none'",
  }).end(html)
}
