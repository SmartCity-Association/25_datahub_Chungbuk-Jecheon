import remarkGfm from 'remark-gfm'
import remarkParse from 'remark-parse'
import { unified } from 'unified'
import { visit } from 'unist-util-visit'

import { normalizeUrl } from 'chat-sdk/lib/normalize-url'

// link 노드 순회 시 필요한 최소 형태
type LinkLikeNode = { url?: string }

// 마크다운 원본 문자열 -> http(s) 링크 URL 배열. fetch를 모르는 순수 함수.
// - remark-gfm 파서를 재사용하므로 본문에 실제 렌더되는 링크와 일치(autolink 포함)
// - image/code 노드는 'link' 타입이 아니므로 자동 제외
// - normalizeUrl 기준으로 중복 제거, 등장 순서 보존
export function extractLinks(markdown: string): string[] {
  if (!markdown) return []

  const tree = unified().use(remarkParse).use(remarkGfm).parse(markdown)

  const seen = new Set<string>()
  const result: string[] = []

  visit(tree, 'link', (node) => {
    const url = (node as LinkLikeNode).url
    if (!url) return
    if (!/^https?:\/\//i.test(url)) return

    const key = normalizeUrl(url)
    if (seen.has(key)) return
    seen.add(key)
    result.push(url)
  })

  return result
}
