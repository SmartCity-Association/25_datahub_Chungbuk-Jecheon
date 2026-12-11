'use client'

import { usePathname, useRouter, useSearchParams } from 'next/navigation'

import { ChevronDown } from 'lucide-react'

import { useDocumentStats } from '@/documents/hooks/use-documents'
import {
  ACCESS_SCOPE_OPTIONS,
  DOCUMENT_KIND_FILTER_OPTIONS,
} from '@/enums/document-options-enum'

/** 목록 필터는 URL 쿼리로 관리한다(뒤로가기·공유가 그대로 동작하도록). */
function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: string
  options: { value: string; label: string }[]
  onChange: (value: string) => void
}) {
  return (
    <div className="relative">
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-label={label}
        className="border-hairline bg-surface text-ink focus:border-brand focus:ring-brand/15 h-8 appearance-none rounded-md border pl-2.5 pr-7 text-[12.5px] outline-none focus:ring-2"
      >
        <option value="">{label} 전체</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown
        className="text-ink-faint pointer-events-none absolute right-2 top-1/2 size-3 -translate-y-1/2"
        strokeWidth={2}
      />
    </div>
  )
}

export function DocsToolbar() {
  const { data: stats, isLoading } = useDocumentStats()
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()

  const accessScope = searchParams.get('access_scope') || ''
  const kindFilter = searchParams.get('filter') || ''

  const setFilter = (key: string, value: string) => {
    const params = new URLSearchParams(searchParams.toString())
    if (value) params.set(key, value)
    else params.delete(key)
    params.set('page', '1') // 필터가 바뀌면 첫 페이지부터 본다
    router.push(`${pathname}?${params.toString()}`)
  }

  return (
    <div className="border-hairline bg-surface flex items-center gap-2.5 border-b px-5 py-3.5">
      <div className="text-ink-muted text-[12.5px]">
        전체{' '}
        <b className="tabular text-ink font-semibold">
          {isLoading ? '...' : stats?.total_documents || 0}
        </b>
        건
      </div>
      <div className="flex-1" />
      <FilterSelect
        label="구분"
        value={kindFilter}
        options={DOCUMENT_KIND_FILTER_OPTIONS}
        onChange={(value) => setFilter('filter', value)}
      />
      <FilterSelect
        label="공개 범위"
        value={accessScope}
        options={ACCESS_SCOPE_OPTIONS}
        onChange={(value) => setFilter('access_scope', value)}
      />
    </div>
  )
}
