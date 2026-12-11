import * as React from 'react'

import { cn } from '@/lib/utils'

type Props = {
  title: string
  /** 타이틀 오른쪽에 붙는 현재 상태 표시(뱃지 등). 조작 컨트롤이 아니라 표시 전용. */
  titleBadge?: React.ReactNode
  subtitle?: string
  right?: React.ReactNode
  className?: string
}

export function PageHeader({ title, titleBadge, subtitle, right, className }: Props) {
  return (
    <div
      className={cn(
        'border-hairline bg-surface flex items-end justify-between gap-4 border-b px-7 pb-3.5 pt-[18px]',
        className
      )}
    >
      <div>
        <div className="flex items-center gap-2">
          <h1 className="text-ink text-[18px] font-semibold leading-tight -tracking-[0.3px]">
            {title}
          </h1>
          {titleBadge}
        </div>
        {subtitle && <p className="text-ink-faint mt-1 text-[12.5px]">{subtitle}</p>}
      </div>
      {right && <div className="flex items-center gap-2">{right}</div>}
    </div>
  )
}
