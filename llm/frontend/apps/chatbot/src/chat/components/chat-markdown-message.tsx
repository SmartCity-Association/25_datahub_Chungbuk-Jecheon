import { memo } from 'react'

import { Markdown } from '@/shared/ui/atom/markdown'

export type ChatMarkdownMessageProps = {
  text?: string
  isStreaming?: boolean
}

export const ChatMarkdownMessage = memo(
  ({ text = '' }: ChatMarkdownMessageProps) => {
    return <Markdown>{text}</Markdown>
  },
  (prev, next) => prev.text === next.text && prev.isStreaming === next.isStreaming
)

ChatMarkdownMessage.displayName = 'ChatMarkdownMessage'
