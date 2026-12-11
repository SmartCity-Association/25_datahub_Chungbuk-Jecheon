import { FOOTNOTE_TOKEN_RE } from './build-footnotes'

/**
 * buildFootnotes가 본문에 심은 ⟦fn:N⟧ 토큰을 sup.footnote-ref 노드로 바꾼다.
 * 대민 챗봇 `apps/chatbot/src/shared/ui/atom/remark-footnote-refs.ts`와 같은 변환이다.
 * admin은 unist-util-visit을 직접 의존하지 않으므로 트리 순회만 직접 한다.
 * 코드 블록/인라인 코드는 text 노드가 아니라 영향을 받지 않는다.
 */

type MdNode = {
  type: string
  value?: string
  children?: MdNode[]
  data?: { hName?: string; hProperties?: Record<string, unknown> }
}

function splitTextNode(value: string): MdNode[] | null {
  if (!value.includes('⟦fn:')) return null

  const nodes: MdNode[] = []
  let last = 0
  FOOTNOTE_TOKEN_RE.lastIndex = 0
  let m: RegExpExecArray | null
  while ((m = FOOTNOTE_TOKEN_RE.exec(value)) !== null) {
    if (m.index > last) nodes.push({ type: 'text', value: value.slice(last, m.index) })
    // 커스텀 노드 타입을 써야 mdast-util-to-hast가 data.hName/hProperties를 존중한다.
    nodes.push({
      type: 'footnoteRef',
      data: { hName: 'sup', hProperties: { className: ['footnote-ref'] } },
      children: [{ type: 'text', value: m[1] }],
    })
    last = m.index + m[0].length
  }
  if (nodes.length === 0) return null
  if (last < value.length) nodes.push({ type: 'text', value: value.slice(last) })
  return nodes
}

function transform(node: MdNode): void {
  if (!node.children) return
  const next: MdNode[] = []
  for (const child of node.children) {
    if (child.type === 'text' && typeof child.value === 'string') {
      const split = splitTextNode(child.value)
      if (split) {
        next.push(...split)
        continue
      }
    }
    transform(child)
    next.push(child)
  }
  node.children = next
}

export function remarkFootnoteRefs() {
  return (tree: MdNode) => {
    transform(tree)
  }
}
