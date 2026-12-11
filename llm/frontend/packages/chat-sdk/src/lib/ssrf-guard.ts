import { lookup } from 'node:dns/promises'
import { isIP } from 'node:net'

const BLOCKED_IPV4 = [
  /^0\./,
  /^10\./,
  /^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\./,
  /^127\./,
  /^169\.254\./,
  /^172\.(1[6-9]|2\d|3[01])\./,
  /^192\.0\.0\./,
  /^192\.0\.2\./,
  /^192\.168\./,
  /^198\.(1[89])\./,
  /^198\.51\.100\./,
  /^203\.0\.113\./,
  /^(22[4-9]|23\d)\./,
  /^(24\d|25[0-5])\./,
]

function isBlockedIp(address: string): boolean {
  const normalized = address.toLowerCase().split('%')[0]
  if (isIP(normalized) === 4) return BLOCKED_IPV4.some((pattern) => pattern.test(normalized))
  if (isIP(normalized) !== 6) return true

  return (
    normalized === '::' ||
    normalized === '::1' ||
    normalized.startsWith('fc') ||
    normalized.startsWith('fd') ||
    /^fe[89ab]/.test(normalized) ||
    normalized.startsWith('ff') ||
    normalized.startsWith('2001:db8:') ||
    (normalized.startsWith('::ffff:') && isBlockedIp(normalized.slice(7)))
  )
}

export function isSafeUrl(_url: string): boolean {
  let u: URL
  try {
    u = new URL(_url)
  } catch {
    return false
  }

  if (u.protocol !== 'http:' && u.protocol !== 'https:') {
    return false
  }

  const host = u.hostname.toLowerCase()
  if (host === 'localhost' || host.endsWith('.localhost')) {
    return false
  }
  if (host === '::1' || host === '[::1]') return false
  if (isIP(host) && isBlockedIp(host)) return false

  return true
}

/**
 * URL 문자열 검사에 더해 DNS의 모든 A/AAAA 결과가 공인 주소인지 확인한다.
 * 리다이렉트 대상마다 다시 호출해야 한다.
 */
export async function assertSafeRemoteUrl(rawUrl: string): Promise<URL> {
  if (!isSafeUrl(rawUrl)) throw new Error('unsafe url')

  const url = new URL(rawUrl)
  const hostname = url.hostname.replace(/^\[|\]$/g, '')
  if (isIP(hostname)) {
    if (isBlockedIp(hostname)) throw new Error('private address')
    return url
  }

  const addresses = await lookup(hostname, { all: true, verbatim: true })
  if (addresses.length === 0 || addresses.some(({ address }) => isBlockedIp(address))) {
    throw new Error('unsafe dns result')
  }
  return url
}
