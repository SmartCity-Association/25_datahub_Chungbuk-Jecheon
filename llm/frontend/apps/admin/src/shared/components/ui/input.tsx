import * as React from 'react'

import { cn } from '@/lib/utils'

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, type, ...props }, ref) => (
  <input
    type={type}
    ref={ref}
    className={cn(
      'border-hairline bg-surface text-ink shadow-card flex h-9 w-full rounded-md border px-3 py-1.5 text-[13px] outline-none transition-colors',
      'placeholder:text-ink-faint',
      'focus:border-brand focus:ring-brand/15 focus:ring-2',
      'disabled:cursor-not-allowed disabled:opacity-50',
      className
    )}
    {...props}
  />
))
Input.displayName = 'Input'
