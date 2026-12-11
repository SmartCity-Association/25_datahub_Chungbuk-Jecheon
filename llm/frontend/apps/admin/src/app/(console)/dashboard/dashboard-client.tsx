'use client'

import Link from 'next/link'

import { Download, Database, Loader2, ChevronRight } from 'lucide-react'

import {
  useKpiOverview,
  useKpiUsers,
  useDatasourceStats,
  useExportKpiCsv,
  useTokenUsage,
} from '@/kpi/hooks/use-kpi'
import type { TokenUsage } from '@/kpi/types'
import { useHealthCheck } from '@/observability/hooks/use-health'
import { Card } from '@/shared/components/admin/card'
import { PageHeader } from '@/shared/components/admin/page-header'
import { ServiceStatusBanner } from '@/shared/components/dashboard/service-status-banner'
import { formatDateTime } from '@/shared/utils/format-date'

// 서비스 목록 (헬스 응답 기반으로 상태 결정)
const SERVICES = [
  { name: 'Admin API', desc: '8003' },
  { name: 'Chat API', desc: '8001' },
  { name: 'RAG Worker', desc: 'Celery' },
  { name: 'Ingest Worker', desc: 'Celery' },
  { name: 'PostgreSQL', desc: 'DB' },
  { name: 'Redis', desc: 'Broker' },
  { name: 'Qdrant', desc: 'Vector' },
  { name: 'RustFS', desc: 'Storage' },
]

type StatTileProps = {
  label: string
  value?: number | null
  unit: string
  hint?: string
}

function StatTile({ label, value, unit, hint }: StatTileProps) {
  return (
    <div className="border-hairline-soft bg-surface-muted flex min-w-0 flex-col gap-1 rounded-lg border px-3 py-2.5">
      <span className="text-ink-muted truncate text-[11.5px]">{label}</span>
      <div className="flex items-baseline gap-1">
        <span className="tabular text-ink text-[22px] font-semibold leading-tight -tracking-[0.5px] lg:text-[24px]">
          {typeof value === 'number' ? value.toLocaleString('ko-KR') : '—'}
        </span>
        <span className="text-ink-faint text-[12px]">{unit}</span>
      </div>
      {hint && <span className="text-ink-faint truncate text-[10.5px]">{hint}</span>}
    </div>
  )
}

type TokenUsageTileProps = {
  usage?: TokenUsage
  isLoading: boolean
}

// 일일 토큰 사용률을 퍼센트와 막대로 표시한다
function TokenUsageTile({ usage, isLoading }: TokenUsageTileProps) {
  const percent = usage ? Math.min(100, Math.max(0, usage.usage_percent)) : 0

  return (
    <div className="border-hairline-soft bg-surface-muted flex min-w-0 flex-col gap-1 rounded-lg border px-3 py-2.5">
      <span className="text-ink-muted truncate text-[11.5px]">토큰 사용량</span>
      <div className="flex items-baseline gap-1">
        <span className="tabular text-ink text-[22px] font-semibold leading-tight -tracking-[0.5px] lg:text-[24px]">
          {isLoading || !usage ? '—' : Math.round(usage.usage_percent).toLocaleString('ko-KR')}
        </span>
        <span className="text-ink-faint text-[12px]">%</span>
      </div>
      <div
        className="bg-hairline mt-1 h-2 w-full overflow-hidden rounded-full"
        role="progressbar"
        aria-label="일일 토큰 사용률"
        aria-valuenow={Math.round(percent)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className="bg-brand h-full rounded-full transition-all"
          style={{ width: `${percent}%` }}
        />
      </div>
      <span className="text-ink-faint truncate text-[10.5px]">일일 토큰 사용률</span>
    </div>
  )
}

export default function DashboardClient() {
  const { data: overview, isLoading: overviewLoading } = useKpiOverview()
  const conversationAnswers = overview?.metrics.find(
    (metric) => metric.code === 'llm_conversation_answer_completed'
  )
  const { data: users, isLoading: usersLoading } = useKpiUsers()
  const { data: tokenUsage, isLoading: tokenUsageLoading } = useTokenUsage()

  const { data: datasourceStats, isLoading: datasourceStatusLoading } = useDatasourceStats()
  const { data: health, isLoading: healthLoading, isError: healthError } = useHealthCheck()

  const { mutate: exportCsv, isPending: isExporting } = useExportKpiCsv()

  const isHealthy = !healthError && health?.status === 'ready'

  // 서비스별 상태 — health 응답 기준 일괄 처리
  const serviceStatus = (healthError: boolean, healthy: boolean) => {
    if (healthError) return 'down'
    if (healthy) return 'healthy'
    return 'loading'
  }

  return (
    <>
      <PageHeader
        title="대시보드"
        subtitle="서비스 운영 현황 한눈에 보기"
        right={
          <button
            onClick={() => exportCsv()}
            disabled={isExporting}
            className="border-hairline bg-surface text-ink-muted hover:bg-surface-muted flex h-[30px] items-center gap-1.5 rounded-[7px] border px-3 text-[12px] transition-colors disabled:opacity-50"
          >
            <Download className="size-3.5" strokeWidth={1.7} />
            CSV 다운로드
          </button>
        }
      />

      {/* 카드가 세로로 줄어들어 내용이 잘리지 않도록 자식은 shrink-0 으로 두고, 넘치는 높이는 스크롤한다 */}
      <div className="flex flex-1 flex-col gap-3 overflow-y-auto px-4 py-3 pb-6 lg:gap-4 lg:px-7 lg:py-5 [&>*]:shrink-0">
        {/* ── 섹션 1: 서비스 이용 현황 (사용자·세션·질의응답·토큰을 한 카드에) ─────── */}
        <Card title="서비스 이용 현황" subtitle="누적 사용자 및 질의응답 처리 현황">
          {usersLoading || overviewLoading ? (
            <div className="flex h-[88px] items-center justify-center">
              <Loader2
                aria-label="이용 현황 불러오는 중"
                className="text-ink-faint size-5 animate-spin"
              />
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                <StatTile label="고유 사용자 수" value={users?.unique_users} unit="명" />
                <StatTile
                  label="총 세션 수"
                  value={users?.total_sessions}
                  unit="건"
                  hint={`최근 세션 ${users?.last_session_at ? formatDateTime(users.last_session_at) : '—'}`}
                />
                <StatTile
                  label="LLM 질의응답 처리건수"
                  value={conversationAnswers?.value}
                  unit="건"
                  hint="정상 답변 건수 기준"
                />
                <TokenUsageTile usage={tokenUsage} isLoading={tokenUsageLoading} />
              </div>
            </div>
          )}
        </Card>

        {/* ── 섹션 2: 서버 상태 ──────────────────────────────── */}
        <Card title="서버 상태">
          {healthLoading ? (
            <div className="flex h-[120px] items-center justify-center">
              <Loader2 className="text-ink-faint size-5 animate-spin" />
            </div>
          ) : (
            <>
              <ServiceStatusBanner
                isLoading={healthLoading}
                isError={healthError}
                isHealthy={isHealthy}
                totalCount={SERVICES.length}
              />
              <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:gap-2">
                {SERVICES.map((svc) => {
                  const status = serviceStatus(healthError, isHealthy)
                  return (
                    <div
                      key={svc.name}
                      className="border-hairline-soft bg-surface-muted flex items-center justify-between rounded-lg border px-2.5 py-1.5 lg:py-2"
                    >
                      <div className="flex flex-col">
                        <span className="text-ink text-[11.5px] font-medium leading-tight">
                          {svc.name}
                        </span>
                        <span className="text-ink-faint text-[10px]">{svc.desc}</span>
                      </div>
                      <span
                        className={
                          status === 'healthy'
                            ? 'size-2 shrink-0 rounded-full bg-emerald-500'
                            : status === 'loading'
                              ? 'size-2 shrink-0 animate-pulse rounded-full bg-amber-400'
                              : 'size-2 shrink-0 rounded-full bg-rose-500'
                        }
                      />
                    </div>
                  )
                })}
              </div>
            </>
          )}
        </Card>

        {/* ── 섹션 3: 지식베이스 연계 (전체 넓이) ─────── */}
        {/* 지식베이스 연계 (기존 공공데이터 연계) */}
        <Card
          title="지식베이스 연계"
          action={
            <Link
              href="/docs"
              className="text-brand-text flex cursor-pointer items-center gap-0.5 text-[11px] font-medium hover:underline"
            >
              문서관리
              <ChevronRight className="size-3.5 shrink-0" strokeWidth={1.7} />
            </Link>
          }
          subtitle={
            datasourceStatusLoading
              ? ''
              : `마지막 업데이트: ${formatDateTime(datasourceStats?.last_updated)}`
          }
        >
          {/* 조회에 실패해 datasourceStats 가 없어도 대시보드 전체가 깨지지 않도록 값 자리는 '—' 로 표시한다 */}
          {datasourceStatusLoading ? (
            <div className="flex h-[120px] items-center justify-center">
              <Loader2 className="text-ink-faint size-5 animate-spin" />
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              <div className="flex items-baseline gap-2">
                <Database className="text-brand size-5" strokeWidth={1.8} />
                <span className="tabular text-ink text-[24px] font-semibold -tracking-[0.5px] lg:text-[28px]">
                  {datasourceStats ? datasourceStats.total_datasources?.toLocaleString() || 0 : '—'}
                </span>
                <span className="text-ink-faint text-[12px]">종</span>
              </div>
              <div className="border-hairline-soft bg-surface-muted flex flex-col gap-2 rounded-lg border p-3">
                <div className="flex justify-between text-[12px]">
                  <span className="text-ink-muted">연계 문서 수</span>
                  <span className="tabular text-ink font-medium">
                    {datasourceStats ? datasourceStats.total_documents?.toLocaleString() || 0 : '—'}
                  </span>
                </div>
                <div className="flex justify-between text-[12px]">
                  <span className="text-ink-muted">최근 연계</span>
                  <span className="tabular text-ink-faint text-[11px]">
                    {datasourceStats?.last_updated
                      ? formatDateTime(datasourceStats.last_updated)
                      : '—'}
                  </span>
                </div>
              </div>
              <div className="border-hairline-soft flex flex-col gap-2 border-t pt-2">
                <span className="text-ink-muted text-[11px] font-medium">연계 유형별 비율</span>
                {!datasourceStats?.by_data_source_type ||
                datasourceStats.by_data_source_type.length === 0 ? (
                  <div className="flex flex-col gap-1">
                    <div className="flex justify-between text-[10px]">
                      <span className="text-ink-faint">
                        {datasourceStats ? '연계된 유형이 없습니다' : '—'}
                      </span>
                      <span className="text-ink-faint">{datasourceStats ? '0건 (0%)' : '—'}</span>
                    </div>
                    <div className="bg-hairline h-1.5 w-full overflow-hidden rounded-full" />
                  </div>
                ) : (
                  <div className="flex flex-col gap-1.5">
                    {datasourceStats.by_data_source_type.map((typeObj: any) => {
                      const total = datasourceStats.total_documents || 1
                      const pct = Math.min(100, Math.round((typeObj.count / total) * 100))
                      return (
                        <div key={typeObj.data_source_type} className="flex flex-col gap-1">
                          <div className="flex justify-between text-[10px]">
                            <span className="text-ink-muted capitalize">
                              {typeObj.data_source_type}
                            </span>
                            <span className="text-ink font-semibold">
                              {typeObj.count}건 ({pct}%)
                            </span>
                          </div>
                          <div className="bg-hairline h-1.5 w-full overflow-hidden rounded-full">
                            <div
                              className="bg-brand h-full rounded-full"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>
              {datasourceStats?.note && !datasourceStats?.by_data_source_type && (
                <span className="text-ink-faint text-[11px]">{datasourceStats.note}</span>
              )}
            </div>
          )}
        </Card>
      </div>
    </>
  )
}
