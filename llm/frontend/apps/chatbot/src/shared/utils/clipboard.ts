import type { RichContents } from 'chat-sdk/types/chat'

export function serializeRichContent(rich: RichContents): string {
  switch (rich.type) {
    case 'text':
      return rich.text
    case 'markdown':
      return rich.text
    case 'button':
      return rich.text ?? ''
    case 'card':
      return rich.cards.map((card) => `${card.title}\n${card.description}`).join('\n\n')
    case 'list':
      return rich.items.map((item) => `- ${item.text}`).join('\n')
    default:
      return ''
  }
}

export function buildCopyText(content?: string, richContent?: RichContents): string {
  if (content && richContent) {
    return `${content}\n${serializeRichContent(richContent)}`
  }
  if (content) {
    return content
  }
  if (richContent) {
    return serializeRichContent(richContent)
  }
  return ''
}
