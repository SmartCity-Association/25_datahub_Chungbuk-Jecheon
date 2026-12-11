'use client'

import { useState } from 'react'

import { Search, Loader2 } from 'lucide-react'

import { useAuditLogs } from '@/audit/hooks/use-audit'
import { PageHeader } from '@/shared/components/admin/page-header'
import { AuditPagination } from '@/shared/components/audit/audit-pagination'
import { AuditTable } from '@/shared/components/audit/audit-table'

export default function AuditPage() {
  const [page, setPage] = useState(1)
  const [resourceType, setResourceType] = useState('')

  const { data, isLoading } = useAuditLogs({
    page,
    page_size: 20,
    resource_type: resourceType || undefined,
  })

  return (
    <>
      <PageHeader
        title="감사 로그"
        subtitle="관리자 및 시스템의 모든 작업 내역을 조회할 수 있습니다."
        right={
          <div className="flex gap-2">
            <select
              className="border-hairline bg-surface focus:ring-brand rounded-md border px-3 py-1.5 text-[12.5px] outline-none focus:ring-1"
              value={resourceType}
              onChange={(e) => {
                setResourceType(e.target.value)
                setPage(1)
              }}
            >
              <option value="">모든 리소스</option>
              <option value="document">문서</option>
              <option value="datasource">데이터소스</option>
              <option value="user">사용자</option>
              <option value="organization">조직</option>
              <option value="system">시스템</option>
            </select>

            <div className="border-hairline bg-surface flex h-[34px] items-center gap-2 rounded-md border px-2.5 shadow-sm">
              <Search className="text-ink-faint h-[14px] w-[14px]" />
              <input
                type="text"
                placeholder="검색..."
                className="text-ink placeholder:text-ink-muted w-[140px] bg-transparent text-[13px] outline-none"
              />
            </div>
          </div>
        }
      />

      {/* 폭은 품질 리포트와 같게 — 최대폭 제한 없이 콘텐츠 영역을 그대로 채운다. */}
      <div className="flex min-h-0 w-full flex-1 flex-col px-7 py-4">
        <div className="border-hairline bg-surface flex min-h-0 flex-1 flex-col overflow-hidden rounded-[10px] border">
          {isLoading ? (
            <div className="flex h-40 items-center justify-center">
              <Loader2 className="text-brand size-6 animate-spin" />
            </div>
          ) : (
            <>
              <div className="flex-1 overflow-auto">
                <AuditTable logs={data?.logs || []} />
              </div>
              {(() => {
                const totalPages = Math.ceil((data?.total ?? 0) / 20)
                return totalPages > 1 ? (
                  <div className="border-hairline bg-surface text-ink-muted flex shrink-0 items-center justify-center border-t px-[18px] py-3 text-[12px]">
                    <AuditPagination page={page} totalPages={totalPages} onPageChange={setPage} />
                  </div>
                ) : null
              })()}
            </>
          )}
        </div>
      </div>
    </>
  )
}
