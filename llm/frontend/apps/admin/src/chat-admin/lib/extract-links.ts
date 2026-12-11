export type ExtractedLink = {
  url: string
  label: string
  /** 링크 줄 끝의 괄호 설명. 예: "(소상공인 지원사업 통합 플랫폼)" */
  description?: string
}

export type LinkSplit = {
  /** 링크 줄을 뺀 본문. */
  body: string
  /** 본문에서 뺀 링크 줄. 같은 주소는 한 번만 남긴다. */
  links: ExtractedLink[]
}

const MARKDOWN_LINK_PATTERN = /\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g
// 한글 조사가 붙어도 주소가 끝나도록 ASCII URL 문자만 받는다.
const BARE_URL_PATTERN = /https?:\/\/[A-Za-z0-9\-._~:/?#@!$&'*+,;=%]+/g
const TRAILING_URL_PUNCTUATION = /[.,;:!?'"]+$/
const LIST_MARKER = /^\s*(?:[-*+]|\d+[.)])\s+/
const INLINE_EMPHASIS = /(\*\*|__|`)/g
const LABEL_SEPARATOR = /\s*(?:[:：]|\s[-–])\s*$/
const TRAILING_DESCRIPTION = /^\s*[(（]([^()（）]+)[)）]\s*$/
const ONLY_PUNCTUATION = /^[\s.,;:!?·]*$/
/** "~요", "~다"로 끝나면 이름이 아니라 문장이다. */
const SENTENCE_ENDING = /(?:요|다|니다)[.!?]?$/
const MAX_LABEL_LENGTH = 30

type FoundLink = { start: number; end: number; url: string; text?: string }

function hostnameOf(url: string): string {
  try {
    return new URL(url).hostname
  } catch {
    return url
  }
}

function findLinks(line: string): FoundLink[] {
  const found: FoundLink[] = []
  for (const match of Array.from(line.matchAll(MARKDOWN_LINK_PATTERN))) {
    const start = match.index ?? 0
    found.push({ start, end: start + match[0].length, url: match[2], text: match[1].trim() })
  }
  for (const match of Array.from(line.matchAll(BARE_URL_PATTERN))) {
    const start = match.index ?? 0
    if (found.some((link) => start >= link.start && start < link.end)) continue
    const url = match[0].replace(TRAILING_URL_PUNCTUATION, '')
    found.push({ start, end: start + url.length, url })
  }
  return found
}

/**
 * 한 줄이 "이름: 주소 (설명)" 형태의 링크 줄이면 링크를 돌려준다.
 * 링크가 둘 이상이거나, 링크 뒤에 괄호 설명 말고 다른 말이 이어지거나, 이름 자리가 문장이면
 * 문장 속 링크로 보고 null을 돌려준다(본문에 그대로 남긴다).
 */
function parseLinkLine(line: string): ExtractedLink | null {
  const content = line.replace(LIST_MARKER, '')
  const found = findLinks(content)
  if (found.length !== 1) return null
  const [link] = found

  const after = content.slice(link.end).replace(INLINE_EMPHASIS, '')
  const descriptionMatch = after.match(TRAILING_DESCRIPTION)
  if (!descriptionMatch && !ONLY_PUNCTUATION.test(after)) return null

  const before = content
    .slice(0, link.start)
    .replace(INLINE_EMPHASIS, '')
    .replace(LABEL_SEPARATOR, '')
    .trim()
  if (before.length > MAX_LABEL_LENGTH || SENTENCE_ENDING.test(before)) return null

  return {
    url: link.url,
    label: before || link.text || hostnameOf(link.url),
    description: descriptionMatch?.[1].trim(),
  }
}

/**
 * 답변 본문에서 링크 줄을 떼어 낸다.
 *
 * rich response 계약에는 링크 블록이 없어서, 답변에 주소가 나오면 화면에서 "관련 링크" 패널을
 * 만든다. 목록 한 줄이 링크 하나뿐인 줄만 패널로 옮기고, 문장 속 링크는 문장이 깨지지 않도록
 * 본문에 남긴다. 같은 링크가 본문과 패널에 두 번 나오지 않는다.
 */
export function splitLinkLines(text: string): LinkSplit {
  const links: ExtractedLink[] = []
  const seen = new Set<string>()
  const kept: string[] = []

  for (const line of text.split('\n')) {
    const link = parseLinkLine(line)
    if (!link) {
      kept.push(line)
      continue
    }
    if (seen.has(link.url)) continue
    seen.add(link.url)
    links.push(link)
  }

  return { body: kept.join('\n').trim(), links }
}
