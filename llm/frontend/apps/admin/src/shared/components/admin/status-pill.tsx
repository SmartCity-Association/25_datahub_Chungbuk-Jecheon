import { CheckCircle2, Clock, XCircle, AlertCircle, ArchiveRestore } from 'lucide-react'

import { DocumentStatus } from '@/documents/types'

export function DocStatusPill({ status }: { status: DocumentStatus | string }) {
  if (status === 'indexed' || status === 'live') {
    return (
      <div className="border-success-border bg-success-bg text-success-text inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none">
        <CheckCircle2 className="size-3" strokeWidth={2.5} />
        완료
      </div>
    )
  }
  if (status === 'review' || status === 'started') {
    return (
      <div className="border-warning-border bg-warning-bg text-warning-text inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none">
        <Clock className="size-3" strokeWidth={2.5} />
        처리중
      </div>
    )
  }
  if (status === 'failed') {
    return (
      <div className="border-danger-border bg-danger-bg text-danger inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none">
        <XCircle className="size-3" strokeWidth={2.5} />
        실패
      </div>
    )
  }
  if (status === 'disabled') {
    return (
      <div className="border-hairline bg-surface-muted text-ink-muted inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none">
        <ArchiveRestore className="size-3" strokeWidth={2.5} />
        제외됨
      </div>
    )
  }
  if (status === 'deleted') {
    return (
      <div className="border-danger-border bg-danger-bg text-danger inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none">
        <XCircle className="size-3" strokeWidth={2.5} />
        영구 삭제
      </div>
    )
  }
  return (
    <div className="border-hairline bg-surface-muted text-ink-muted inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none">
      <AlertCircle className="size-3" strokeWidth={2.5} />
      대기
    </div>
  )
}

