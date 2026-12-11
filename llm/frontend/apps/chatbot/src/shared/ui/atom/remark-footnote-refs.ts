import type { Root, Text, RootContent } from 'mdast'
import { visit, SKIP } from 'unist-util-visit'

import { FOOTNOTE_TOKEN_RE } from 'chat-sdk/lib/build-footnotes'

// buildFootnotes가 본문에 심은 ⟦fn:N⟧ 토큰을 찾아, 번호를 자식 텍스트로 갖는
// sup.footnote-ref 노드로 치환한다. 실제 배지 스타일은 markdown.tsx의 sup
// 컴포넌트 매핑에서 입힌다. 코드 블록/인라인 코드는 text 노드가 아니라 미영향.
export function remarkFootnoteRefs() {
  return (tree: Root) => {
    visit(tree, 'text', (node: Text, index, parent) => {
      if (index == null || !parent) return
      if (!node.value.includes('⟦fn:')) return

      const value = node.value
      const nodes: RootContent[] = []
      let last = 0

      FOOTNOTE_TOKEN_RE.lastIndex = 0
      let m: RegExpExecArray | null
      while ((m = FOOTNOTE_TOKEN_RE.exec(value)) !== null) {
        if (m.index > last) {
          nodes.push({ type: 'text', value: value.slice(last, m.index) })
        }
        // 커스텀 노드 타입(footnoteRef)을 써야 mdast-util-to-hast의 unknown 핸들러가
        // data.hName/hProperties를 존중해 <sup class="footnote-ref">로 만든다.
        // (type:'text'는 전용 핸들러가 hName을 무시하고 순수 텍스트로만 변환한다.)
        nodes.push({
          type: 'footnoteRef',
          data: { hName: 'sup', hProperties: { className: ['footnote-ref'] } },
          children: [{ type: 'text', value: m[1] }],
        } as unknown as RootContent)
        last = m.index + m[0].length
      }

      if (nodes.length === 0) return
      if (last < value.length) {
        nodes.push({ type: 'text', value: value.slice(last) })
      }

      parent.children.splice(index, 1, ...nodes)
      // 새로 삽입한 노드들은 다시 방문하지 않도록 다음 인덱스로 건너뛴다.
      return [SKIP, index + nodes.length]
    })
  }
}
