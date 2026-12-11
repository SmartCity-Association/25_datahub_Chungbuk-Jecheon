import { NextRequest } from 'next/server'

import { ogParse, isEmptyPreview } from 'chat-sdk/lib/og-parser'
import { assertSafeRemoteUrl, isSafeUrl } from 'chat-sdk/lib/ssrf-guard'

export const runtime = 'nodejs'

const FETCH_TIMEOUT_MS = 5000
const MAX_REDIRECTS = 3
const MAX_HTML_BYTES = 1024 * 1024

async function fetchHtml(
  startUrl: string,
  signal: AbortSignal
): Promise<{ html: string; url: string }> {
  let currentUrl = startUrl

  for (let redirectCount = 0; redirectCount <= MAX_REDIRECTS; redirectCount += 1) {
    const safeUrl = await assertSafeRemoteUrl(currentUrl)
    const res = await fetch(safeUrl, {
      signal,
      redirect: 'manual',
      headers: {
        Accept: 'text/html,application/xhtml+xml',
        'User-Agent': 'SmartCityLinkPreview/1.0',
      },
    })

    if (res.status >= 300 && res.status < 400) {
      const location = res.headers.get('location')
      if (!location || redirectCount === MAX_REDIRECTS) throw new Error('invalid redirect')
      currentUrl = new URL(location, safeUrl).href
      continue
    }

    if (!res.ok) throw new Error('upstream error')
    const contentType = res.headers.get('content-type')?.toLowerCase() ?? ''
    if (!contentType.includes('text/html') && !contentType.includes('application/xhtml+xml')) {
      throw new Error('not html')
    }

    const declaredLength = Number(res.headers.get('content-length') ?? 0)
    if (declaredLength > MAX_HTML_BYTES) throw new Error('response too large')

    if (!res.body) return { html: '', url: safeUrl.href }
    const reader = res.body.getReader()
    const chunks: Uint8Array[] = []
    let received = 0
    let chunk = await reader.read()
    while (!chunk.done) {
      const { value } = chunk
      received += value.byteLength
      if (received > MAX_HTML_BYTES) {
        await reader.cancel()
        throw new Error('response too large')
      }
      chunks.push(value)
      chunk = await reader.read()
    }

    const bytes = new Uint8Array(received)
    let offset = 0
    for (const chunk of chunks) {
      bytes.set(chunk, offset)
      offset += chunk.byteLength
    }
    return { html: new TextDecoder().decode(bytes), url: safeUrl.href }
  }

  throw new Error('too many redirects')
}

export async function GET(_req: NextRequest) {
  const url = _req.nextUrl.searchParams.get('url')
  if (!url) {
    return Response.json({ error: 'url is required' }, { status: 422 })
  }

  if (!isSafeUrl(url)) {
    return Response.json({ error: 'url is not allowed' }, { status: 422 })
  }

  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS)

  try {
    const { html, url: finalUrl } = await fetchHtml(url, controller.signal)
    const preview = ogParse(html, finalUrl)
    if (isEmptyPreview(preview)) {
      return Response.json({ error: 'empty preview' }, { status: 422 })
    }
    return Response.json(preview, { status: 200 })
  } catch {
    return Response.json({ error: 'failed to fetch' }, { status: 422 })
  } finally {
    clearTimeout(timer)
  }
}
