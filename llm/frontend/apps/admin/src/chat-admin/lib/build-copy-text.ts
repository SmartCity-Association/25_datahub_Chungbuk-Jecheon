import type { AssistantMessage, RichResponseBlock, RichResponseBlocksContent } from '../types'

function serializeBlock(block: RichResponseBlock): string {
  switch (block.type) {
    case 'list':
      return [block.text, ...block.items.map((item) => `- ${item.text}`)]
        .filter(Boolean)
        .join('\n')
    default:
      // card 블록은 생산자가 본문 목록을 잘라 만든 것이라 본문과 겹친다. 화면은 본문을 숨기고
      // 카드를 보여 주지만, 복사는 도입 문장까지 담긴 본문 한 벌만 넣는다.
      // button 블록의 text는 답변의 첫 문장이라 본문과 겹치고, 액션은 답변 내용이 아니다.
      return ''
  }
}

/**
 * 복사 버튼에 넣을 답변 텍스트.
 * 대민 챗봇의 `buildCopyText`(shared/utils/clipboard.ts)처럼 본문 뒤에 rich 블록을 잇는다.
 * 단, 본문과 겹치는 card·button 블록은 넣지 않는다.
 * markdown/text 포맷의 rich response는 본문과 같은 값이라 넣지 않는다.
 */
export function buildCopyText(message: AssistantMessage): string {
  const body = message.sections
    .map((section) => [section.heading, section.text].filter(Boolean).join('\n'))
    .filter(Boolean)
    .join('\n\n')

  const content = message.richResponse?.content
  const blocks =
    content && typeof content !== 'string' ? ((content as RichResponseBlocksContent).blocks ?? []) : []
  const rich = blocks.map(serializeBlock).filter(Boolean).join('\n\n')

  return [body, rich].filter(Boolean).join('\n') || message.richResponse?.fallback_text || ''
}
