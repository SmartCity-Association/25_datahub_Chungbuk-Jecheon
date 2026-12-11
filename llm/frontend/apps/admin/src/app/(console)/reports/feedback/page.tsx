'use client'

import { useMemo, useState } from 'react'

import { ChevronLeft, ChevronRight, Download, Loader2, RefreshCw } from 'lucide-react'

import { LlmQualitySection } from '@/feedback-report/components/llm-quality-section'
import {
  useExportFeedbackCsv,
  useFeedbackEntries,
  useFeedbackSummary,
} from '@/feedback-report/hooks/use-feedback-report'
import { DislikeReasonSchema, REASON_LABELS, type DislikeReason } from '@/feedback-report/types'
import { Card } from '@/shared/components/admin/card'
import { PageHeader } from '@/shared/components/admin/page-header'
import { Badge } from '@/shared/components/ui/badge'
import { Button } from '@/shared/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { formatDateTime } from '@/shared/utils/format-date'

function currentSeoulMonth(): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
  }).formatToParts(new Date())
  const year = parts.find((part) => part.type === 'year')?.value
  const month = parts.find((part) => part.type === 'month')?.value
  return `${year}-${month}`
}

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`
}

function moveMonth(value: string, offset: number): string {
  const [year, month] = value.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1 + offset, 1))
  return `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, '0')}`
}

const REASON_BADGE_CLASSES: Record<DislikeReason, string> = {
  incorrect_or_incomplete: 'bg-slate-100 text-slate-600',
  irrelevant_sources: 'bg-blue-50 text-blue-600',
  missing_information: 'bg-amber-50 text-amber-700',
  style_or_tone: 'bg-violet-50 text-violet-600',
  other: 'bg-rose-50 text-rose-600',
}

const REASON_PROGRESS_CLASSES: Record<DislikeReason, string> = {
  incorrect_or_incomplete: 'bg-slate-400',
  irrelevant_sources: 'bg-blue-400',
  missing_information: 'bg-amber-400',
  style_or_tone: 'bg-violet-400',
  other: 'bg-rose-400',
}

export default function FeedbackReportPage() {
  const llmQualityEnabled = process.env.NEXT_PUBLIC_LLM_QUALITY_REPORT_ENABLED !== 'false'
  const [month, setMonth] = useState(currentSeoulMonth)
  const [reason, setReason] = useState<DislikeReason | null>(null)
  const [page, setPage] = useState(1)
  const {
    data: summary,
    isLoading: summaryLoading,
    error: summaryError,
    refetch: refetchSummary,
  } = useFeedbackSummary(month)
  const entries = useFeedbackEntries(month, reason, page)
  const exportCsv = useExportFeedbackCsv()

  const totalPages = useMemo(
    () => Math.max(1, Math.ceil((entries.data?.total ?? 0) / 20)),
    [entries.data?.total]
  )

  const handleMonthChange = (value: string) => {
    if (!value) return
    setMonth(value)
    setPage(1)
  }

  const currentMonth = currentSeoulMonth()

  const handleReasonChange = (value: string) => {
    setReason(value ? DislikeReasonSchema.parse(value) : null)
    setPage(1)
  }

  return (
    <>
      <PageHeader
        title="품질 리포트"
        subtitle="자동 품질 신호와 사용자 피드백을 함께 확인합니다."
        right={
          <>
            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-label="이전 달"
                onClick={() => handleMonthChange(moveMonth(month, -1))}
              >
                <ChevronLeft className="size-3.5" />
                이전 달
              </Button>
              <input
                type="month"
                value={month}
                max={currentMonth}
                onChange={(event) => handleMonthChange(event.target.value)}
                aria-label="조회 월"
                className="border-hairline bg-surface text-ink h-8 rounded-md border px-2.5 text-[12px]"
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-label="다음 달"
                disabled={month >= currentMonth}
                onClick={() => handleMonthChange(moveMonth(month, 1))}
              >
                다음 달
                <ChevronRight className="size-3.5" />
              </Button>
            </div>
            <Button
              variant="outline"
              onClick={() => exportCsv.mutate({ month, reason })}
              disabled={exportCsv.isPending}
            >
              {exportCsv.isPending ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Download className="size-3.5" />
              )}
              CSV 다운로드
            </Button>
          </>
        }
      />

      <main className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto p-4 pb-8 lg:px-7 lg:py-6 [&>*]:shrink-0">
        {llmQualityEnabled ? <LlmQualitySection month={month} /> : null}
        {summaryError ? (
          <ErrorState onRetry={() => refetchSummary()} />
        ) : summaryLoading ? (
          <LoadingState />
        ) : summary ? (
          <>
            <Card title="전체 피드백 현황">
              {summaryLoading ? (
                <div className="flex h-[120px] items-center justify-center">
                  <Loader2 className="text-ink-faint size-5 animate-spin" />
                </div>
              ) : (
                <div className="grid grid-cols-[repeat(auto-fit,minmax(180px,1fr))] gap-3">
                  <div className="border-hairline-soft bg-surface-muted flex min-h-[76px] flex-col justify-center gap-1.5 rounded-lg border px-3.5 py-3">
                    <span className="text-ink-muted text-[11px] font-medium leading-snug">
                      긍정 피드백
                    </span>
                    <span className="tabular text-ink text-[20px] font-semibold leading-tight -tracking-[0.3px] lg:text-[24px]">
                      {summary.total_likes.toLocaleString()}
                    </span>
                  </div>
                  <div className="border-hairline-soft bg-surface-muted flex min-h-[76px] flex-col justify-center gap-1.5 rounded-lg border px-3.5 py-3">
                    <span className="text-ink-muted text-[11px] font-medium leading-snug">
                      부정 피드백
                    </span>
                    <span className="tabular text-ink text-[20px] font-semibold leading-tight -tracking-[0.3px] lg:text-[24px]">
                      {summary.total_dislikes.toLocaleString()}
                    </span>
                  </div>
                  <div className="border-hairline-soft bg-surface-muted flex min-h-[76px] flex-col justify-center gap-1.5 rounded-lg border px-3.5 py-3">
                    <span className="text-ink-muted text-[11px] font-medium leading-snug">
                      전체 피드백 대비
                    </span>
                    <span className="tabular text-ink text-[20px] font-semibold leading-tight -tracking-[0.3px] lg:text-[24px]">
                      {formatPercent(summary.dislike_ratio)}
                    </span>
                  </div>
                  <div className="border-hairline-soft bg-surface-muted flex min-h-[76px] flex-col justify-center gap-1.5 rounded-lg border px-3.5 py-3">
                    <span className="text-ink-muted text-[11px] font-medium leading-snug">
                      전월 대비
                    </span>
                    <span className="tabular text-ink text-[20px] font-semibold leading-tight -tracking-[0.3px] lg:text-[24px]">
                      {summary.previous_month_comparable && summary.previous_month_delta !== null
                        ? `${summary.previous_month_delta >= 0 ? '+' : ''}${formatPercent(summary.previous_month_delta)}`
                        : '비교불가'}
                    </span>
                  </div>
                </div>
              )}
            </Card>

            <Card title="사유별 분포" subtitle="복수 응답이므로 합계가 100%를 초과할 수 있습니다.">
              <div className="flex flex-col gap-4 pt-1">
                {summary.breakdown.map((item) => (
                  <div
                    key={item.reason}
                    className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 md:grid-cols-[220px_minmax(180px,1fr)_96px] xl:grid-cols-[260px_minmax(240px,1fr)_96px]"
                  >
                    <span className="text-ink-muted truncate text-[12px]" title={item.label}>
                      {item.label}
                    </span>
                    <div className="bg-hairline col-span-2 h-2 overflow-hidden rounded-full md:col-span-1 md:col-start-2 md:row-start-1">
                      <div
                        className={`h-full rounded-full ${REASON_PROGRESS_CLASSES[item.reason]}`}
                        style={{ width: `${Math.min(100, item.percent * 100)}%` }}
                      />
                    </div>
                    <span className="tabular text-ink-muted col-start-2 row-start-1 text-right text-[12px] md:col-start-3">
                      {item.count.toLocaleString()} · {formatPercent(item.percent)}
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          </>
        ) : null}

        <Card
          title="최근 부정 피드백"
          action={
            <select
              value={reason ?? ''}
              onChange={(event) => handleReasonChange(event.target.value)}
              aria-label="싫어요 사유 필터"
              className="border-hairline bg-surface text-ink h-8 rounded-md border px-2 text-[12px]"
            >
              <option value="">전체 사유</option>
              {Object.entries(REASON_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          }
        >
          {entries.isError ? (
            <ErrorState onRetry={() => entries.refetch()} />
          ) : entries.isLoading ? (
            <LoadingState />
          ) : entries.data?.items.length ? (
            <>
              <div className="h-[420px] overflow-auto [&>div]:overflow-visible">
                <Table className="min-w-[1400px] table-fixed">
                  <TableHeader className="sticky top-0 z-10">
                    <TableRow>
                      <TableHead className="w-[220px]">생성일</TableHead>
                      <TableHead className="w-[420px]">사유</TableHead>
                      <TableHead className="w-[240px]">코멘트</TableHead>
                      <TableHead className="w-[360px]">프롬프트 버전(당시 활성)</TableHead>
                      <TableHead className="w-[200px]">메시지 ID</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {entries.data.items.map((entry) => (
                      <TableRow key={entry.id} className="h-12">
                        <TableCell className="whitespace-nowrap py-2 text-[12px]">
                          {formatDateTime(entry.created_at)}
                        </TableCell>
                        <TableCell className="py-2">
                          <div className="flex flex-wrap gap-1.5">
                            {entry.dislike_reasons.map((item) => (
                              <Badge key={item} className={REASON_BADGE_CLASSES[item]}>
                                {REASON_LABELS[item]}
                              </Badge>
                            ))}
                          </div>
                        </TableCell>
                        <TableCell
                          className="max-w-[360px] truncate py-2"
                          title={entry.comment ?? ''}
                        >
                          {entry.comment || '—'}
                        </TableCell>
                        <TableCell className="py-2 font-mono text-[11px]">
                          {Object.entries(entry.prompt_versions)
                            .sort(([a], [b]) => a.localeCompare(b))
                            .map(([key, version]) => `${key} v${version}`)
                            .join(' · ') || '—'}
                        </TableCell>
                        <TableCell
                          className="max-w-[190px] truncate py-2 font-mono text-[11px]"
                          title={entry.message_id}
                        >
                          {entry.message_id}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
              <div className="flex items-center justify-between pt-3">
                <span className="text-ink-faint text-[11px]">
                  총 {entries.data.total.toLocaleString()}건
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page === 1}
                    onClick={() => setPage((value) => value - 1)}
                  >
                    이전
                  </Button>
                  <span className="tabular text-ink-muted text-[12px]">
                    {page} / {totalPages}
                  </span>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={!entries.data.has_next}
                    onClick={() => setPage((value) => value + 1)}
                  >
                    다음
                  </Button>
                </div>
              </div>
            </>
          ) : (
            <div className="text-ink-faint flex h-32 items-center justify-center text-[12px]">
              선택한 조건에 해당하는 부정 피드백이 없습니다.
            </div>
          )}
        </Card>
      </main>
    </>
  )
}

function LoadingState() {
  return (
    <div className="text-ink-faint flex h-32 items-center justify-center">
      <Loader2 className="size-5 animate-spin" />
    </div>
  )
}

function ErrorState({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex h-32 flex-col items-center justify-center gap-2">
      <span className="text-danger text-[12px]">데이터를 불러오지 못했습니다.</span>
      <Button variant="outline" size="sm" onClick={onRetry}>
        <RefreshCw className="size-3.5" /> 다시 시도
      </Button>
    </div>
  )
}
