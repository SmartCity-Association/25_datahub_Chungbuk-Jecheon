'use client'

import { useState } from 'react'

import { ChevronRight, X } from 'lucide-react'

import type { RichResponseButtonBlock } from 'chat-sdk/types/message'

type PromptButtonOptionsProps = {
  block: RichResponseButtonBlock
  onSelect: (text: string) => void
  onClose: () => void
}

export function PromptButtonOptions({ block, onSelect, onClose }: PromptButtonOptionsProps) {
  const [customText, setCustomText] = useState('')

  const handleCustomSubmit = () => {
    const text = customText.trim()
    if (!text) return
    onSelect(text)
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-[0_8px_30px_rgba(0,0,0,0.12)]">
      <div className="flex items-start justify-between gap-3 border-b border-gray-100 px-4 py-3">
        <span className="text-[13px] font-medium leading-relaxed text-zinc-800">{block.text}</span>
        <button
          type="button"
          onClick={onClose}
          aria-label="닫기"
          className="-mr-1 -mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-md text-zinc-400 hover:bg-gray-100 hover:text-zinc-600"
        >
          <X className="size-4" />
        </button>
      </div>

      <div className="flex flex-col py-1">
        {block.actions.map((action) => (
          <button
            key={action.key}
            type="button"
            onClick={() => onSelect(action.text)}
            className="flex items-center justify-between gap-2 px-4 py-2.5 text-left text-[13px] font-medium text-zinc-800 hover:bg-gray-50"
          >
            <span>{action.text}</span>
            <ChevronRight className="size-3.5 shrink-0 text-zinc-400" />
          </button>
        ))}

        <div className="px-4 py-2.5">
          <span className="text-[13px] font-medium text-zinc-500">기타</span>
          <input
            value={customText}
            onChange={(e) => setCustomText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                e.preventDefault()
                handleCustomSubmit()
              }
            }}
            placeholder="여기에 답변을 입력하세요"
            className="mt-1.5 w-full rounded-lg border border-gray-200 bg-white px-3 py-1.5 text-[13px] text-zinc-800 outline-none placeholder:text-zinc-400 focus:border-gray-300"
          />
        </div>
      </div>
    </div>
  )
}
