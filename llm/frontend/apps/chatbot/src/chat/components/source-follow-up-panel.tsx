'use client'

import { FollowUpQuestions } from 'chat-sdk/types/chat'

interface FollowUpPanelProps {
  questions: FollowUpQuestions[]
  onSelect?: (text: string) => void
}

export function FollowUpPanel({ questions, onSelect }: FollowUpPanelProps) {
  return (
    <div className="mt-4">
      <div className="mb-2 text-[11px] font-medium uppercase tracking-[0.4px] text-zinc-500">
        이어서 질문하기
      </div>
      <div className="flex flex-col gap-1.5">
        {questions.map((q) => (
          <button
            key={q.id}
            onClick={() => onSelect?.(q.text)}
            className="flex items-center justify-between rounded-lg border border-[#ededed] bg-white px-3 py-2.5 text-left text-[13px] leading-[1.4] text-zinc-800 hover:border-[#e4e4e7] hover:bg-zinc-50"
          >
            <span>{q.text}</span>
            <svg
              className="h-[13px] w-[13px] flex-shrink-0 stroke-zinc-400"
              viewBox="0 0 24 24"
              fill="none"
              strokeWidth="2"
              strokeLinecap="round"
            >
              <path d="M5 12h14M13 5l7 7-7 7" />
            </svg>
          </button>
        ))}
      </div>
    </div>
  )
}
