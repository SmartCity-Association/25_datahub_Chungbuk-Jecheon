import { FileText } from 'lucide-react'

import { useDownloadDocument } from '@/documents/hooks/use-download'

import { documentKey } from '../lib/group-sources'

import type { Footnote } from '../lib/build-footnotes'
import type { ChatSource } from '../types'

type Props = {
  sources: ChatSource[]
  /** 본문에서 근거 구간을 찾은 각주. 없으면 유사도 표기 없이 칩만 그린다. */
  footnotes?: Footnote[]
}

/** 칩 하나에 얹는 인용 번호와 유사도. 비어 있으면 본문에서 인용되지 않은 문서다. */
type Citation = { index: number; score?: number }

const chipClassName =
  'border-hairline bg-surface-muted flex items-center gap-1.5 rounded-[7px] border px-2.5 py-1.5'

/**
 * 요구사항 변경: 유사도는 소수점 셋째 자리까지 반올림해 표기한다.
 * toFixed만 쓰면 1.0005 → "1.000"처럼 부동소수점 오차로 내림되는 값이 있어 먼저 반올림한다.
 */
function formatScore(score: number): string {
  return (Math.round(Number((score * 1000).toPrecision(12))) / 1000).toFixed(3)
}

/** 대민 source-panel과 같은 표기: [번호]/유사도. 유사도가 없으면 [번호]만. */
function formatCitations(citations: Citation[]): string {
  return citations
    .map(({ index, score }) =>
      typeof score === 'number' ? `[${index}]/${formatScore(score)}` : `[${index}]`
    )
    .join('')
}

function ChipLabel({ source, citations }: { source: ChatSource; citations: Citation[] }) {
  return (
    <>
      {citations.length > 0 ? (
        <span className="text-brand-text text-[11.5px] font-semibold">
          {formatCitations(citations)}
        </span>
      ) : null}
      <FileText className="text-ink-faint size-3 shrink-0" aria-hidden="true" />
      <span className="text-ink-muted text-[11.5px]">
        {source.fileName} · {source.page}
      </span>
    </>
  )
}

/**
 * 요구사항 변경: 출처를 눌러 원문을 확인할 수 있어야 한다.
 * 문서 관리 화면과 같은 admin-api download-url을 쓴다(대화 첨부 문서는 그 대화의 관리자에게만 허용).
 */
function DownloadableSourceChip({
  source,
  downloadId,
  citations,
}: {
  source: ChatSource
  downloadId: string
  citations: Citation[]
}) {
  const { mutate: download, isPending } = useDownloadDocument()

  return (
    <button
      type="button"
      onClick={() => download(downloadId)}
      disabled={isPending}
      title="원문 받기"
      className={`${chipClassName} hover:bg-hairline-soft cursor-pointer transition-colors disabled:cursor-wait disabled:opacity-60`}
    >
      <ChipLabel source={source} citations={citations} />
    </button>
  )
}

/**
 * 출처 칩. 문서 단위로 하나씩 그린다(대민 source-panel과 같은 표기).
 * 요구사항 변경: 본문에 인용된 문서는 대민 챗봇처럼 [번호]/유사도를 앞에 붙이고 앞쪽에 둔다.
 * 인용된 문서끼리는 첫 인용 번호순, 인용되지 않은 문서는 서버 순서(관련도 순)를 유지한다.
 * document_id가 없는 출처는 받을 원문이 없어 누를 수 없는 칩으로 남긴다.
 */
export function ChatSourceChips({ sources, footnotes = [] }: Props) {
  if (sources.length === 0) return null

  // 문서 키 → 인용 번호 목록. 한 문서가 여러 문장에서 인용되면 번호가 여러 개 쌓인다.
  const citationMap = new Map<string, Citation[]>()
  for (const footnote of footnotes) {
    const key = documentKey(footnote.source)
    const items = citationMap.get(key) ?? []
    items.push({ index: footnote.index, score: footnote.source.similarity_score })
    citationMap.set(key, items)
  }

  const rendered = sources.map((source) => ({
    source,
    citations: (citationMap.get(source.documentId) ?? []).sort((a, b) => a.index - b.index),
  }))
  rendered.sort((a, b) => {
    const aCited = a.citations.length > 0
    const bCited = b.citations.length > 0
    if (aCited !== bCited) return aCited ? -1 : 1
    if (aCited) return a.citations[0].index - b.citations[0].index
    return 0
  })

  return (
    <div className="flex flex-wrap gap-1.5">
      {rendered.map(({ source, citations }) =>
        source.downloadId ? (
          <DownloadableSourceChip
            key={source.documentId}
            source={source}
            downloadId={source.downloadId}
            citations={citations}
          />
        ) : (
          <div key={source.documentId} className={chipClassName}>
            <ChipLabel source={source} citations={citations} />
          </div>
        )
      )}
    </div>
  )
}
