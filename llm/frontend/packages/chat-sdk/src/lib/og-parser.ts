import * as cheerio from 'cheerio'

import type { LinkPreview } from 'chat-sdk/types/link-preview'

// TODO: 실제 에셋 경로로 교체
export const DEFAULT_OG_IMAGE = '/images/link-preview-default.png'

function pickMeta($: cheerio.CheerioAPI, selectors: string[]): string | null {
  for (const sel of selectors) {
    const v = $(sel).first().attr('content')?.trim()
    if (v) return v
  }
  return null
}

function toAbsolute(src: string, _baseUrl?: string): string {
  if (!_baseUrl) return src
  try {
    return new URL(src, _baseUrl).href
  } catch {
    return src
  }
}

// HTML 문자열 -> OG 파싱 반환. fetch를 모르는 순수 함수 (cheerio파싱)
export function ogParse(_html: string, _baseUrl?: string): LinkPreview {
  const $ = cheerio.load(_html)

  const title =
    pickMeta($, ['meta[property="og:title"]']) ?? ($('title').first().text().trim() || null)
  const description = pickMeta($, ['meta[property="og:description"]', 'meta[name="description"]'])
  const rawImage = pickMeta($, ['meta[property="og:image"]'])
  const siteName = pickMeta($, ['meta[property="og:site_name"]'])

  const result: LinkPreview = {
    title,
    description,
    image: rawImage ? toAbsolute(rawImage, _baseUrl) : DEFAULT_OG_IMAGE,
    siteName,
  }
  return result
}

// 실제 로직(스텁 아님): title/description 모두 없으면 empty
export function isEmptyPreview(p: LinkPreview): boolean {
  return !p.title && !p.description
}
