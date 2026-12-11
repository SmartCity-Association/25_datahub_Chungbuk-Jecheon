import * as React from 'react'

import { cn } from '@/lib/utils'

type Props = {
  title?: string
  subtitle?: string
  action?: React.ReactNode
  className?: string
  children: React.ReactNode
}

export function Card({ title, subtitle, action, className, children }: Props) {
  return (
    <div
      className={cn(
        'bg-surface border-hairline flex flex-col overflow-hidden rounded-[10px] border',
        className
      )}
    >
      {(title || action) && (
        <div className="flex items-center justify-between gap-2 px-3.5 pb-2.5 pt-3">
          <div>
            {title && (
              <div className="text-ink text-[13px] font-semibold -tracking-[0.2px]">{title}</div>
            )}
            {subtitle && <div className="text-ink-faint mt-0.5 text-[11.5px]">{subtitle}</div>}
          </div>
          {action}
        </div>
      )}
      <div className="flex min-h-0 flex-1 flex-col px-3.5 pb-3.5">{children}</div>
    </div>
  )
}
