'use client'

import { useState, useEffect, useRef } from 'react'

import { format } from 'date-fns'
import { Calendar, RefreshCw, Download } from 'lucide-react'
import { type DateRange } from 'react-day-picker'

import { useExportKpiCsv } from '@/kpi/hooks/use-kpi'
import { cn } from '@/lib/utils'
import RangeCalendar from '@/shared/components/ui/range-calendar'

const PERIODS = [
  { id: '24h', label: '24h' },
  { id: '7d', label: '7일' },
  { id: '30d', label: '30일' },
  { id: '90d', label: '90일' },
]

export function DashboradSearchHeader({ defaultPeriod = '7d' }: { defaultPeriod?: string }) {
  const { mutate: exportCsv, isPending: isExporting } = useExportKpiCsv()
  const [active, setActive] = useState(defaultPeriod)
  const [dateRange, setDateRange] = useState<DateRange | undefined>({
    from: new Date(2026, 4, 15), // 2026.05.15
    to: new Date(2026, 4, 21), // 2026.05.21
  })
  const [showRangeCalendar, setShowRangeCalendar] = useState(false)

  const containerRef = useRef<HTMLDivElement>(null)

  // 공통 조회 처리 함수. 조회 API 연동 전이라 아직 하는 일이 없다.
  // (기간을 콘솔에 찍던 로그는 프로덕션 번들에까지 실려 제거했다.)
  const handleSearch = (_range: DateRange | undefined) => {}

  // 24h, 7일, 30일, 90일 세그먼트 버튼 선택 시 날짜 동기화 및 조회
  const handlePeriodChange = (periodId: string) => {
    setActive(periodId)
    const today = new Date()
    today.setHours(0, 0, 0, 0)
    
    let newRange: DateRange | undefined

    switch (periodId) {
      case '24h':
        newRange = { from: today, to: today }
        break
      case '7d':
        const from7 = new Date(today)
        from7.setDate(today.getDate() - 6)
        newRange = { from: from7, to: today }
        break
      case '30d':
        const from30 = new Date(today)
        from30.setDate(today.getDate() - 29)
        newRange = { from: from30, to: today }
        break
      case '90d':
        const from90 = new Date(today)
        from90.setDate(today.getDate() - 89)
        newRange = { from: from90, to: today }
        break
      default:
        newRange = dateRange
    }

    setDateRange(newRange)
    handleSearch(newRange)
  }

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        if (showRangeCalendar) {
          let finalRange = dateRange
          // 시작일만 선택된 상태에서 바깥을 클릭해 닫힐 때, 종료일도 시작일과 같게 설정
          if (dateRange?.from && !dateRange?.to) {
            finalRange = {
              from: dateRange.from,
              to: dateRange.from,
            }
            setDateRange(finalRange)
          }
          
          // 외부 영역 클릭 시에도 보정된 범위로 조회 함수 실행
          handleSearch(finalRange)
          setShowRangeCalendar(false)
        }
      }
    }

    document.addEventListener('mousedown', handleClickOutside)
    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [showRangeCalendar, dateRange])

  const formatDateRange = (range: DateRange | undefined) => {
    if (!range) return '날짜 선택'
    const fromStr = range.from ? format(range.from, 'yyyy.MM.dd') : ''
    const toStr = range.to ? format(range.to, 'yyyy.MM.dd') : ''
    if (fromStr && toStr) return `${fromStr} — ${toStr}`
    return fromStr || '날짜 선택'
  }

  return (
    <div className="flex items-center gap-2">
      {/* date range */}
      <div className="relative" ref={containerRef}>
        <button
          onClick={() => setShowRangeCalendar(!showRangeCalendar)}
          className="tabular border-hairline bg-surface text-ink hover:bg-surface-muted flex h-[30px] items-center gap-2 rounded-md border px-3 text-[12.5px] transition-colors"
        >
          <Calendar className="text-ink-faint h-[13px] w-[13px]" strokeWidth={1.7} />
          {formatDateRange(dateRange)}
        </button>
        {showRangeCalendar && (
          <div className="border-hairline bg-surface absolute right-0 top-full z-50 mt-1.5 rounded-lg border shadow-lg">
            <RangeCalendar
              selected={dateRange}
              onSelect={setDateRange}
              onSearch={(range) => {
                handleSearch(range)
                setShowRangeCalendar(false)
              }}
              className="w-[580px] p-2"
            />
          </div>
        )}
      </div>

      {/* segmented */}
      <div className="border-hairline bg-surface-muted inline-flex rounded-md border p-0.5">
        {PERIODS.map((p) => (
          <button
            key={p.id}
            onClick={() => handlePeriodChange(p.id)}
            className={cn(
              'tabular h-[26px] rounded-[5px] px-2.5 text-[12px] transition-colors',
              active === p.id
                ? 'bg-surface text-ink shadow-card font-medium'
                : 'text-ink-muted hover:text-ink'
            )}
          >
            {p.label}
          </button>
        ))}
      </div>

      {/* refresh */}
      <button
        title="새로고침"
        className="border-hairline bg-surface text-ink-muted hover:bg-surface-muted flex h-[30px] w-[30px] items-center justify-center rounded-md border transition-colors"
      >
        <RefreshCw className="size-3.5" strokeWidth={1.7} />
      </button>

      {/* csv export */}
      <button
        title="CSV 내보내기"
        onClick={() => exportCsv()}
        disabled={isExporting}
        className="border-hairline bg-surface text-ink-muted hover:bg-surface-muted flex h-[30px] items-center justify-center gap-1.5 rounded-md border px-2.5 transition-colors disabled:opacity-50"
      >
        <Download className="size-3.5" strokeWidth={1.7} />
        <span className="text-[12.5px]">CSV</span>
      </button>
    </div>
  )
}
