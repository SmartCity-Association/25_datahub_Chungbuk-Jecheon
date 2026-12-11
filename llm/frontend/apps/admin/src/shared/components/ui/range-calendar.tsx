'use client'
import * as React from 'react'

import { subDays, startOfMonth } from 'date-fns'
import { ko } from 'date-fns/locale'
import { type DateRange } from 'react-day-picker'

import { cn } from '@/lib/utils'
import { Button } from '@/shared/components/ui/button'
import { Calendar } from '@/shared/components/ui/calendar'
import { Card, CardContent } from '@/shared/components/ui/card'


interface RangeCalendarProps {
  selected?: DateRange
  onSelect?: (range: DateRange | undefined) => void
  onSearch?: (range: DateRange | undefined) => void
  className?: string
}

export default function RangeCalendar({ selected, onSelect, onSearch, className }: RangeCalendarProps) {
  const [internalRange, setInternalRange] = React.useState<DateRange | undefined>({
    from: new Date(new Date().getFullYear(), 4, 15), // 기본값 5월 15일
    to: new Date(new Date().getFullYear(), 4, 21), // 기본값 5월 21일
  })

  const dateRange = selected !== undefined ? selected : internalRange
  const setDateRange = onSelect !== undefined ? onSelect : setInternalRange

  // 정교한 날짜 범위 선택 커스텀 핸들러
  const handleSelect = (range: DateRange | undefined, selectedDay: Date) => {
    // 1. 기존에 시작일과 종료일이 모두 차 있는 상태였다면, 새로 클릭한 날을 시작일로 삼아 초기화
    if (dateRange?.from && dateRange?.to) {
      const newRange = { from: selectedDay, to: undefined }
      setDateRange(newRange)
    }
    // 2. 기존에 시작일만 있었던 상태에서 새로 클릭한 날짜가 시작일보다 과거라면 시작일을 갱신하고 종료일 비움
    else if (dateRange?.from && selectedDay < dateRange.from) {
      const newRange = { from: selectedDay, to: undefined }
      setDateRange(newRange)
    }
    // 3. 그 외의 경우에는 react-day-picker의 기본 매핑 결과 반영
    else {
      setDateRange(range)
    }
  }

  // 자주 쓰는 빠른 기간 선택 프리셋
  const presets = [
    {
      label: '오늘',
      getValue: () => {
        const today = new Date()
        return { from: today, to: today }
      },
    },
    {
      label: '어제',
      getValue: () => {
        const yesterday = subDays(new Date(), 1)
        return { from: yesterday, to: yesterday }
      },
    },
    {
      label: '최근 7일',
      getValue: () => {
        const today = new Date()
        return { from: subDays(today, 6), to: today }
      },
    },
    {
      label: '최근 30일',
      getValue: () => {
        const today = new Date()
        return { from: subDays(today, 29), to: today }
      },
    },
    {
      label: '이번 달',
      getValue: () => {
        const today = new Date()
        return { from: startOfMonth(today), to: today }
      },
    },
  ]

  const handlePresetClick = (range: DateRange) => {
    setDateRange(range)
  }

  return (
    <Card className={cn('mx-auto flex w-fit flex-col overflow-hidden p-0', className)}>
      <div className="flex flex-row">
        {/* 프리셋 사이드바 */}
        {/* <div className="w-[110px] border-r border-hairline flex flex-col gap-1 p-3 bg-surface-muted select-none shrink-0">
          <div className="text-[10px] font-semibold text-ink-faint px-2 mb-1.5 tracking-wider uppercase">
            빠른 선택
          </div>
          {presets.map((p) => (
            <button
              key={p.label}
              onClick={() => handlePresetClick(p.getValue())}
              className="text-left px-2.5 py-1.5 rounded-md text-[12px] text-ink-muted hover:text-brand-text hover:bg-brand-soft/40 transition-all font-medium leading-none"
            >
              {p.label}
            </button>
          ))}
        </div> */}

        {/* 캘린더 영역 */}
        <CardContent className="flex-1 p-0">
          <Calendar
            mode="range"
            defaultMonth={dateRange?.from}
            selected={dateRange}
            onSelect={handleSelect}
            numberOfMonths={2}
            disabled={(date) => date < new Date('1900-01-01')}
            locale={ko}
          />
        </CardContent>
      </div>

      {/* 하단 조회 버튼 영역 */}
      <div className="border-t border-hairline p-3 flex justify-end bg-surface-muted gap-2 shrink-0">
        <Button
          onClick={() => onSearch?.(dateRange)}
          className="h-[28px] text-[12px] px-4 font-semibold rounded-md"
        >
          조회
        </Button>
      </div>
    </Card>
  )
}
