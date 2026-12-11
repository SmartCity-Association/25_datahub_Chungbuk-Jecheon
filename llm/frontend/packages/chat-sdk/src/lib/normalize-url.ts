// dedup 키 생성 : 동일 리소스를 같은 문자열로 수렴. 실패시 원본 반환
export function normalizeUrl(url: string): string {
  try {
    const u = new URL(url)
    u.hash = ''
    u.searchParams.sort()
    if (u.pathname.length > 1 && u.pathname.endsWith('/')) {
      u.pathname = u.pathname.slice(0, -1)
    }
    const key = u.toString()
    return key
  } catch {
    return url
  }
}
