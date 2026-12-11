'use client'

import { ChevronRight } from 'lucide-react'

import type { RichResponseButtonBlock } from 'chat-sdk/types/message'

type InlineButtonOptionsProps = {
  block: RichResponseButtonBlock
  onSelect: (text: string) => void
}

// 이력/취소된 응답 버블 안에 그대로 노출되는 인라인 버튼(pill) 목록.
// 실시간 마지막 응답은 입력창 위 floating 팝업(PromptButtonOptions)으로 대신 노출된다.
export function InlineButtonOptions({ block, onSelect }: InlineButtonOptionsProps) {
  return (
    <div className="mb-2 flex flex-col gap-1.5">
      {block.text && (
        <span className="pb-2 text-[12px] font-medium uppercase tracking-[0.4px] text-zinc-500">
          {block.text}
        </span>
      )}
      <div className="flex flex-wrap gap-2">
        {block.actions.map((action) => (
          <button
            key={action.key}
            type="button"
            onClick={() => onSelect(action.text)}
            className="inline-flex items-center gap-1.5 rounded-full border border-gray-200 bg-white px-3.5 py-1.5 text-[13px] font-medium text-zinc-800 hover:bg-gray-200"
          >
            {action.text}
            <ChevronRight className="ml-1 size-3" />
          </button>
        ))}
      </div>
    </div>
  )
}
