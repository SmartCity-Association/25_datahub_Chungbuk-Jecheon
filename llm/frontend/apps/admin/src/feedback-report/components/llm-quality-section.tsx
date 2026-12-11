'use client'

import { useEffect, useMemo, useState } from 'react'

import { AlertCircle, Loader2, RefreshCw } from 'lucide-react'

import {
  useLlmQualityEntries,
  useLlmQualitySummary,
} from '@/feedback-report/hooks/use-feedback-report'
import type { LlmQualityType } from '@/feedback-report/types'
import { Card } from '@/shared/components/admin/card'
import { Button } from '@/shared/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'

const LABELS: Record<LlmQualityType, string> = {
  answer_failure: '답변 완료 실패',
  ungrounded: '근거성 기준 미달',
}

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`
}

export function LlmQualitySection({ month }: { month: string }) {
  const [selectedType, setSelectedType] = useState<LlmQualityType>('ungrounded')
  const [page, setPage] = useState(1)
  const summary = useLlmQualitySummary(month)
  const entries = useLlmQualityEntries(month, selectedType, page)
  const data = summary.data
  const entriesData = entries.data

  useEffect(() => setPage(1), [month, selectedType])

  const totalPages = useMemo(
    () => Math.max(1, Math.ceil((entriesData?.total ?? 0) / 4)),
    [entriesData?.total]
  )

  if (summary.isLoading) {
    return (
      <Card title="자동 품질 진단">
        <LoadingState />
      </Card>
    )
  }
  if (summary.isError || !data) {
    return (
      <Card title="자동 품질 진단">
        <ErrorState onRetry={() => summary.refetch()} />
      </Card>
    )
  }

  if (!data) return null
  const recommendation =
    data[selectedType].count > 0
      ? (entriesData?.recommendation ?? data.recommendations[selectedType])
      : null

  return (
    <Card
      title="자동 품질 진단"
      subtitle={`전체 답변 ${data.population.eligible_terminal_answers.toLocaleString()}건을 기준으로 분석했습니다.`}
    >
      <div className="flex flex-col gap-5">
        <div className="grid grid-cols-2 gap-3">
          {(['answer_failure', 'ungrounded'] as const).map((type) => {
            const card = data[type]
            const selected = selectedType === type
            return (
              <button
                key={type}
                type="button"
                aria-pressed={selected}
                onClick={() => setSelectedType(type)}
                className={`focus-visible:ring-brand/20 min-h-[112px] rounded-lg border bg-white p-4 text-left outline-none transition focus-visible:ring-2 ${
                  selected ? 'border-brand ring-brand ring-1 ring-inset' : 'border-hairline-soft'
                }`}
              >
                <span className="text-ink-muted text-[12px] font-medium">{LABELS[type]}</span>
                <div className="mt-2 flex items-baseline gap-2">
                  <strong className="text-ink text-[28px] tabular-nums">
                    {card.count.toLocaleString()}건
                  </strong>
                  <span className="text-ink-muted text-[11px]">{formatPercent(card.rate)}</span>
                </div>
                <div className="text-ink-faint mt-2 flex items-center justify-between gap-3 text-[11px]">
                  <span>전월 {card.previous_count.toLocaleString()}건</span>
                  <span className="text-ink-muted text-[11px]">
                    <strong
                      className={`font-medium ${
                        card.delta_count > 0
                          ? 'text-danger'
                          : card.delta_count < 0
                            ? 'text-success'
                            : 'text-ink-muted'
                      }`}
                    >
                      {card.delta_count > 0 ? '+' : ''}
                      {card.delta_count}건
                    </strong>
                  </span>
                </div>
              </button>
            )
          })}
        </div>

        <div className="grid items-stretch gap-3 lg:grid-cols-3">
          <section
            aria-live="polite"
            className="border-hairline-soft bg-surface min-w-0 overflow-hidden rounded-lg border lg:col-span-2"
          >
            <div className="border-hairline-soft flex items-center justify-between gap-3 border-b px-3.5 py-3">
              <h3 className="text-ink text-[13px] font-semibold">{LABELS[selectedType]} 질문</h3>
              <span className="text-ink-faint shrink-0 text-[11px]">
                최근 {entriesData?.items.length ?? 0}건 · 총{' '}
                {(entriesData?.total ?? 0).toLocaleString()}건
              </span>
            </div>
            <div className="px-3.5 pb-3.5">
              {entries.isLoading ? (
                <LoadingState />
              ) : entries.isError ? (
                <ErrorState onRetry={() => entries.refetch()} />
              ) : entriesData?.items.length ? (
                <>
                  <Table className="table-fixed">
                    <TableHeader>
                      <TableRow>
                        <TableHead>질문</TableHead>
                        <TableHead className="w-[120px]">최종 점수</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {entriesData.items.map((item) => (
                        <TableRow key={item.id}>
                          <TableCell className="truncate" title={item.question_excerpt}>
                            {item.question_excerpt || '—'}
                          </TableCell>
                          <TableCell>
                            {item.final_score === null ? '—' : item.final_score.toFixed(2)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>

                  <div className="mt-3 flex items-center justify-between gap-4">
                    <div className="text-ink-faint flex min-w-0 items-center gap-1.5 text-[11px] leading-5">
                      <AlertCircle className="size-3.5 shrink-0" aria-hidden="true" />
                      <p>
                        보안 정책으로 차단된 질문은 품질 저하 집계에서 제외하며, 질문 원문은
                        개인정보 마스킹 후 표시합니다.
                      </p>
                    </div>
                    <div className="ml-auto flex shrink-0 items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={page === 1}
                        onClick={() => setPage((value) => value - 1)}
                      >
                        이전
                      </Button>
                      <span className="text-ink-muted text-[12px]">
                        {page} / {totalPages}
                      </span>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={!entriesData.has_next}
                        onClick={() => setPage((value) => value + 1)}
                      >
                        다음
                      </Button>
                    </div>
                  </div>
                </>
              ) : (
                <div className="text-ink-faint flex h-24 items-center justify-center text-[12px]">
                  선택한 기간에는 {LABELS[selectedType]} 항목이 없습니다.
                </div>
              )}
            </div>
          </section>

          <aside
            aria-live="polite"
            className="border-hairline-soft bg-surface flex min-w-0 flex-col rounded-lg border p-4"
          >
            {recommendation ? (
              <>
                <div className="text-ink-faint text-[11px] font-semibold uppercase tracking-wider">
                  진단 및 개선 제안
                </div>
                <h3 className="text-ink mt-2.5 text-[15px] font-semibold leading-6">
                  {recommendation.title}
                </h3>
                <p className="text-ink-muted mt-2 text-[13px] leading-5">
                  {recommendation.description}
                </p>
                <ol className="mt-4 grid gap-3">
                  {recommendation.actions.map((action, index) => (
                    <li
                      key={action}
                      className="text-ink-muted grid grid-cols-[22px_minmax(0,1fr)] items-start gap-2.5 text-[12px] leading-[1.6]"
                    >
                      <span className="bg-brand-soft text-brand-text grid size-[22px] place-items-center rounded-full text-[10px] font-semibold">
                        {index + 1}
                      </span>
                      <span>{action}</span>
                    </li>
                  ))}
                </ol>
              </>
            ) : (
              <div className="flex flex-1 items-center justify-center px-4 text-center">
                <p className="text-ink-faint text-[12px]">
                  {LABELS[selectedType]} 항목이 있을 경우 여기에 개선 제안 내용이 표시됩니다.
                </p>
              </div>
            )}
          </aside>
        </div>
      </div>
    </Card>
  )
}

function LoadingState() {
  return (
    <div className="text-ink-faint flex h-28 items-center justify-center">
      <Loader2 className="size-5 animate-spin" />
    </div>
  )
}

function ErrorState({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex h-28 flex-col items-center justify-center gap-2">
      <span className="text-danger text-[12px]">자동 품질 진단을 불러오지 못했습니다.</span>
      <Button variant="outline" size="sm" onClick={onRetry}>
        <RefreshCw className="size-3.5" /> 다시 시도
      </Button>
    </div>
  )
}
