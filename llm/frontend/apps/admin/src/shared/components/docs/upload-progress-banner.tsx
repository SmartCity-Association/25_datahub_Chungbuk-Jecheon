'use client'

import { Loader2, AlertCircle, X } from 'lucide-react'

/**
 * 진행 상황 배너 프리미티브.
 *
 * 남은 사용처는 문서 상세의 재색인 알림 하나다('progress' | 'completed' | 'failed').
 * 업로드 진행은 문서관리의 진행 카드 목록(pending-uploads-panel)으로 옮겨 갔다.
 * 'idle'·'processing' 은 그 시절 이름이라 지금은 쓰이지 않지만, 숨김 처리 분기가
 * 이 값들을 받아도 안전하게 동작하므로 유니온에 남겨 둔다.
 */
export type ProgressBannerPhase = 'idle' | 'progress' | 'processing' | 'completed' | 'failed'

export type ProgressBannerProps = {
  phase: ProgressBannerPhase
  progress: number
  message?: string
  errorMessage?: string
  dismiss: () => void
  title?: string
  /** 진행 배너 하단에 덧붙일 안내 한 줄. */
  note?: string
}

export function ProgressBanner({
  phase,
  progress,
  message,
  errorMessage,
  dismiss,
  title = '문서 처리',
  note,
}: ProgressBannerProps) {
  if (phase === 'idle' || phase === 'completed') return null

  if (phase === 'failed') {
    return (
      <div className="border-hairline flex items-center gap-2.5 border-b border-red-200 bg-red-50 px-5 py-2.5">
        <AlertCircle className="size-4 shrink-0 text-red-500" strokeWidth={2} />
        <div className="flex-1 text-[12.5px] text-red-600">
          {title} 실패 — {errorMessage}
        </div>
        <button className="text-red-400 hover:text-red-600" onClick={dismiss} aria-label="닫기">
          <X className="size-3.5" strokeWidth={1.8} />
        </button>
      </div>
    )
  }

  // 진행중('processing' | 'progress')
  return (
    <div className="border-hairline bg-brand-soft flex flex-col gap-1.5 border-b px-5 py-2.5">
      <div className="flex items-center gap-2.5">
        <Loader2 className="text-brand size-4 shrink-0 animate-spin" strokeWidth={2} />
        <div className="text-ink flex-1 text-[12.5px]">
          {title} 중{message ? ` — ${message}` : ''}
        </div>
        <div className="tabular text-ink-muted text-[12px] font-medium">{progress}%</div>
      </div>
      <div className="bg-surface h-1.5 w-full overflow-hidden rounded-full">
        <div
          className="bg-brand h-full rounded-full transition-all duration-500"
          style={{ width: `${Math.min(Math.max(progress, 0), 100)}%` }}
        />
      </div>
      {note && <div className="text-ink-faint text-[11.5px]">{note}</div>}
    </div>
  )
}
