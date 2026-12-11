import { ChatThreadActionType } from 'chat-sdk/enums/chat-streaming-enum'
import type { RichResponse, RichResponseButtonBlock } from 'chat-sdk/types/message'
import type { ChatResponseThread, ChatThreadState } from 'chat-sdk/types/thread'

import { pickButtonBlock } from './pick-button-block'

export type SurfacedButton = {
  reqId: string
  block: RichResponseButtonBlock
}

function getRichResponse(thread: ChatResponseThread): RichResponse | undefined {
  const event = thread.events.find(
    (e) => e.type === ChatThreadActionType.RichResponse && e.data.rich_response
  )
  return event?.data.rich_response as RichResponse | undefined
}

// 마지막 응답이 실시간(non-history)일 때만 그 응답의 button 블록을 입력창 위로 올린다.
// 이력/취소된 마지막 응답이면 입력창 노출 없이 버블 인라인(기존 동작)으로 둔다.
export function selectSurfacedButton(threads: ChatThreadState): SurfacedButton | null {
  for (let i = threads.length - 1; i >= 0; i--) {
    const thread = threads[i]
    if (thread.type !== 'response') continue

    if (thread.is_history || thread.is_cancelled) return null

    const block = pickButtonBlock(getRichResponse(thread))
    return block ? { reqId: thread.req_id, block } : null
  }
  return null
}
