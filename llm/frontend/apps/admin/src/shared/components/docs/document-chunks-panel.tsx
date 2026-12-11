'use client'

import { useState, type ReactNode } from 'react'

import { ChevronLeft, ChevronRight } from 'lucide-react'

import { useDocumentChunks } from '@/documents/hooks/use-documents'

/** textarea 고정 높이. 응답이 길어도 카드가 늘어나지 않고 이 안에서만 스크롤한다. */
const JSON_BOX_HEIGHT = 'h-[420px]'
/** 서버 상한(GET /documents/{id}/chunks 의 page_size le=100). 그 이상은 페이지로 넘긴다. */
const CHUNKS_PER_PAGE = 100

type SectionProps = {
  title: string
  /** 제목 오른쪽 회색 보조 텍스트(건수 등). */
  hint?: string
  children: ReactNode
}

/** 기본 닫힘 아코디언. 열기 전에는 내용을 렌더하지 않는다. */
function Accordion({ title, hint, children }: SectionProps) {
  const [open, setOpen] = useState(false)
  return (
    <div className="border-hairline overflow-hidden rounded-md border">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="bg-surface-muted hover:bg-surface-muted/70 flex w-full items-center gap-1.5 px-3.5 py-2.5 text-left transition-colors"
      >
        <ChevronRight
          className={`text-ink-faint size-3.5 transition-transform ${open ? 'rotate-90' : ''}`}
          strokeWidth={2}
        />
        <span className="text-ink text-[13px] font-semibold">{title}</span>
        {hint && <span className="text-ink-faint text-[12px]">{hint}</span>}
      </button>
      {open && <div className="border-hairline border-t p-3.5">{children}</div>}
    </div>
  )
}

/**
 * 문서 상세의 청크 응답 원본 뷰어.
 *
 * 청크 본문을 카드로 따로 그리지 않는다 — 같은 요청의 같은 데이터라
 * 청크별 카드는 이 JSON 을 풀어 쓴 것에 지나지 않았다.
 */
export function DocumentChunksPanel({ documentId }: { documentId: string }) {
  const [page, setPage] = useState(1)
  const { data, isLoading, isError } = useDocumentChunks(documentId, {
    page,
    page_size: CHUNKS_PER_PAGE,
  })
  const chunks = data?.chunks ?? []
  const total = data?.total ?? chunks.length
  const totalPages = Math.max(1, Math.ceil(total / CHUNKS_PER_PAGE))
  const rangeStart = (page - 1) * CHUNKS_PER_PAGE + 1
  const rangeEnd = rangeStart + chunks.length - 1

  const hint = isLoading
    ? '불러오는 중…'
    : totalPages > 1
      ? `청크 ${total}건 중 ${rangeStart}–${rangeEnd}`
      : `청크 ${total}건`

  return (
    <Accordion title="응답 원본 (JSON)" hint={hint}>
      {isError ? (
        <p className="text-ink-muted py-6 text-center text-[12.5px]">응답을 불러오지 못했습니다.</p>
      ) : (
        <>
          <textarea
            readOnly
            value={data ? JSON.stringify(data, null, 2) : '{}'}
            aria-label="청크 응답 원본 JSON"
            className={`border-hairline bg-surface-muted text-ink w-full resize-none rounded-md border px-3 py-2 font-mono text-[11.5px] leading-[1.6] outline-none ${JSON_BOX_HEIGHT}`}
          />
          <p className="text-ink-faint mt-1.5 text-[11px]">GET /documents/{documentId}/chunks</p>

          {totalPages > 1 && (
            <div className="border-hairline mt-3 flex items-center justify-center gap-2 border-t pt-3">
              <button
                type="button"
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page <= 1}
                className="text-ink-muted hover:bg-surface-muted flex size-6 items-center justify-center rounded-[5px] transition-colors disabled:opacity-30"
                aria-label="이전 청크 묶음"
              >
                <ChevronLeft className="size-3.5" strokeWidth={2} />
              </button>
              <span className="text-ink-muted tabular text-[12px]">
                {page} / {totalPages}
              </span>
              <button
                type="button"
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page >= totalPages}
                className="text-ink-muted hover:bg-surface-muted flex size-6 items-center justify-center rounded-[5px] transition-colors disabled:opacity-30"
                aria-label="다음 청크 묶음"
              >
                <ChevronRight className="size-3.5" strokeWidth={2} />
              </button>
            </div>
          )}
        </>
      )}
    </Accordion>
  )
}
