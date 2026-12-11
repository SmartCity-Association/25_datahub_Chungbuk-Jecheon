// rich response 에서 첫 button

import type {
  RichResponse,
  RichResponseBlocksContent,
  RichResponseButtonBlock,
} from 'chat-sdk/types/message'

export function pickButtonBlock(rich?: RichResponse | null): RichResponseButtonBlock | null {
  if (!rich) return null

  const content = rich.content
  if (typeof content === 'string') return null

  const block = (content as RichResponseBlocksContent).blocks?.find((b) => b.type === 'button')
  return (block as RichResponseButtonBlock | undefined) ?? null
}
