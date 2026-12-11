'use client'

import { ChevronLeft, ChevronRight } from 'lucide-react'

const PAGES_PER_GROUP = 10

/** 페이지 번호를 10개씩 묶어 보여 주고, 화살표로 이전·다음 묶음으로 옮긴다. */
export function AuditPagination({
  page,
  totalPages,
  onPageChange,
}: {
  page: number
  totalPages: number
  onPageChange: (page: number) => void
}) {
  const groupStart = Math.floor((page - 1) / PAGES_PER_GROUP) * PAGES_PER_GROUP + 1
  const groupEnd = Math.min(groupStart + PAGES_PER_GROUP - 1, totalPages)
  const arrowClassName =
    'text-ink-muted hover:bg-surface-muted flex h-[26px] min-w-[26px] items-center justify-center rounded-[5px] transition-colors disabled:pointer-events-none disabled:opacity-40'

  return (
    <div className="flex items-center gap-1">
      <button
        type="button"
        aria-label="이전 10페이지"
        disabled={groupStart === 1}
        onClick={() => onPageChange(groupStart - 1)}
        className={arrowClassName}
      >
        <ChevronLeft className="size-3.5" strokeWidth={1.8} />
      </button>
      {Array.from({ length: groupEnd - groupStart + 1 }, (_, i) => groupStart + i).map((p) => (
        <button
          key={p}
          type="button"
          aria-current={p === page ? 'page' : false}
          onClick={() => onPageChange(p)}
          className={`tabular h-[26px] min-w-[26px] rounded-[5px] text-[12px] transition-colors ${
            p === page
              ? 'bg-brand-soft text-brand-text font-semibold'
              : 'text-ink-muted hover:bg-surface-muted'
          }`}
        >
          {p}
        </button>
      ))}
      <button
        type="button"
        aria-label="다음 10페이지"
        disabled={groupEnd === totalPages}
        onClick={() => onPageChange(groupEnd + 1)}
        className={arrowClassName}
      >
        <ChevronRight className="size-3.5" strokeWidth={1.8} />
      </button>
    </div>
  )
}
