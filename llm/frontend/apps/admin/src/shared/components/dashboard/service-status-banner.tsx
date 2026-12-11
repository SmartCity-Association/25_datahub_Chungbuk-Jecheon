import { cn } from '@/lib/utils'

type Props = {
  isLoading: boolean
  isError: boolean
  isHealthy: boolean
  totalCount?: number
}

export function ServiceStatusBanner({ isLoading, isError, isHealthy, totalCount = 8 }: Props) {
  if (isLoading) return null

  const variant = isError ? 'error' : isHealthy ? 'ok' : 'warn'

  const config = {
    ok: {
      label: `전체 ${totalCount}개 서비스 정상 운영 중`,
      dot: 'bg-emerald-500',
      container: 'bg-success-bg border-[rgba(27,138,82,0.25)] text-success',
    },
    warn: {
      label: '일부 서비스 확인이 필요합니다',
      dot: 'bg-amber-400',
      container: 'bg-warning-bg border-[rgba(178,92,0,0.25)] text-warning',
    },
    error: {
      label: '서비스 연결 실패 — 네트워크를 확인하세요',
      dot: 'bg-rose-500',
      container: 'bg-danger-bg border-[rgba(200,67,67,0.25)] text-danger',
    },
  }[variant]

  return (
    <div
      className={cn(
        'mb-2.5 flex items-center gap-2 rounded-[7px] border px-3 py-2 text-[12px]',
        config.container
      )}
    >
      <span className={cn('size-[7px] shrink-0 rounded-full', config.dot)} />
      {config.label}
    </div>
  )
}
