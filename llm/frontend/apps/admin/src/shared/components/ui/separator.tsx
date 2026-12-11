import * as React from 'react'

import { cn } from '@/lib/utils'

export function Separator({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div role="separator" className={cn('bg-hairline h-px w-full', className)} {...props} />
}
