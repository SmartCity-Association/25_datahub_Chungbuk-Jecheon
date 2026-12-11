'use client'

import { Loader2, RefreshCw, ServerOff } from 'lucide-react'

import type { ChatReadinessViewStatus } from 'chat-sdk/types/readiness'
import { Button } from '@/shared/ui/atom/button'

type ChatAvailabilityNoticeProps = {
  status: ChatReadinessViewStatus
  isFetching: boolean
  onRetry: () => void
}

const CONTENT: Record<
  ChatReadinessViewStatus,
  { title: string; description: string; retryable: boolean }
> = {
  loading: {
    title: '채팅 서비스를 준비하고 있습니다',
    description: '잠시만 기다려 주세요.',
    retryable: false,
  },
  ready: {
    title: '',
    description: '',
    retryable: false,
  },
  deploying: {
    title: '모델을 전환하고 있습니다',
    description: '완료되면 자동으로 채팅이 활성화됩니다.',
    retryable: false,
  },
  unavailable: {
    title: '현재 서비스를 이용할 수 없습니다',
    description: '서비스 점검이 끝난 후 다시 이용해 주세요.',
    retryable: true,
  },
  unknown: {
    title: '서비스 상태를 확인하고 있습니다',
    description: '잠시 후 다시 확인해 주세요.',
    retryable: true,
  },
  network_error: {
    title: '서버에 연결할 수 없습니다',
    description: '네트워크 연결을 확인해 주세요.',
    retryable: true,
  },
}

export function ChatAvailabilityNotice({
  status,
  isFetching,
  onRetry,
}: ChatAvailabilityNoticeProps) {
  const content = CONTENT[status]
  const showSpinner = isFetching || status === 'loading' || status === 'deploying'

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-[82px] items-center gap-3 rounded-xl border border-zinc-200 bg-zinc-50 px-4 py-3"
    >
      {showSpinner ? (
        <Loader2 aria-hidden className="size-5 shrink-0 animate-spin text-blue-600" />
      ) : (
        <ServerOff aria-hidden className="size-5 shrink-0 text-zinc-500" />
      )}

      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-zinc-800">{content.title}</p>
        <p className="mt-1 text-xs text-zinc-500">{content.description}</p>
      </div>

      {content.retryable && (
        <Button type="button" variant="outline" size="sm" disabled={isFetching} onClick={onRetry}>
          <RefreshCw aria-hidden className="mr-1 size-3.5" />
          다시 확인
        </Button>
      )}
    </div>
  )
}
