'use client'

import { AlertCircle, Loader2, X } from 'lucide-react'

import { useUploadQueueSync } from '@/documents/hooks/use-upload-queue-sync'
import { useUploadQueue } from '@/documents/stores/upload-queue'

/**
 * 업로드 진행 카드 목록. 문서 목록 테이블 위에 붙는다.
 *
 * 문서 목록과 한 테이블로 합치지 않는 이유는 목록이 서버 페이지네이션·필터를 따르기 때문이다.
 * 진행 중인 파일은 아직 서버에 행이 없어서 total 과 어긋나고, 2페이지나 nl2sql 필터에서도
 * 튀어나온다. 별도 영역으로 두면 그 문제가 통째로 사라진다(설계 5.1).
 *
 * 큐가 비면 아무것도 그리지 않는다 — 평소 화면은 이 컴포넌트가 없을 때와 같아야 한다.
 */
export function PendingUploadsPanel() {
  // 폴링·대조 루프는 이 컴포넌트 수명에 묶는다. 문서관리를 벗어나면 조회가 멈추고,
  // 돌아오면 마운트 대조가 결론을 맞춘다.
  useUploadQueueSync()

  const uploads = useUploadQueue((s) => s.uploads)
  const remove = useUploadQueue((s) => s.remove)

  if (uploads.length === 0) return null

  const processingCount = uploads.filter((item) => item.state === 'processing').length

  return (
    <div className="border-hairline bg-surface-muted flex flex-col gap-2 border-b px-5 py-3">
      <span className="text-ink-faint text-[12px] font-medium">
        {processingCount > 0 ? `업로드 중 (${processingCount})` : '업로드 실패'}
      </span>

      {uploads.map((item) =>
        item.state === 'failed' ? (
          <div
            key={item.jobId}
            className="flex items-start gap-2.5 rounded-md border border-red-200 bg-red-50 px-3 py-2.5"
          >
            <AlertCircle className="mt-0.5 size-4 shrink-0 text-red-500" strokeWidth={2} />
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="truncate text-[13px] font-medium text-red-600">{item.filename}</span>
              <span className="text-[12px] text-red-500">{item.error}</span>
            </div>
            <button
              className="text-red-400 hover:text-red-600"
              onClick={() => remove(item.jobId)}
              aria-label={`${item.filename} 알림 닫기`}
            >
              <X className="size-3.5" strokeWidth={1.8} />
            </button>
          </div>
        ) : (
          <div
            key={item.jobId}
            className="border-hairline bg-surface flex flex-col gap-1.5 rounded-md border px-3 py-2.5"
          >
            <div className="flex items-center gap-2.5">
              <Loader2 className="text-brand size-4 shrink-0 animate-spin" strokeWidth={2} />
              <span className="text-ink min-w-0 flex-1 truncate text-[13px] font-medium">
                {item.filename}
              </span>
              <span className="tabular text-ink-muted text-[12px] font-medium">
                {item.progress}%
              </span>
            </div>
            {item.message && (
              <span className="text-ink-faint pl-[26px] text-[11.5px]">{item.message}</span>
            )}
            <div className="bg-surface-muted h-1.5 w-full overflow-hidden rounded-full">
              <div
                className="bg-brand h-full rounded-full transition-all duration-500"
                style={{ width: `${Math.min(Math.max(item.progress, 0), 100)}%` }}
              />
            </div>
          </div>
        )
      )}
    </div>
  )
}
