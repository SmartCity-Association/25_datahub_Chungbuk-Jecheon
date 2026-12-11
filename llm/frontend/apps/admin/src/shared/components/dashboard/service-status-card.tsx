import { cn } from '@/lib/utils'

import { Card } from '../admin/card'

export function ServiceStatusCard() {
  const services = [
    { name: 'api-gateway', value: '38ms', status: 'ok' },
    { name: 'auth', value: '12ms', status: 'ok' },
    { name: 'inference-1', value: '220ms', status: 'ok' },
    { name: 'inference-2', value: '241ms', status: 'ok' },
    { name: 'rag-index', value: 're-indexing', status: 'warn' },
    { name: 'worker-q', value: '3 jobs', status: 'ok' },
    { name: 'postgres', value: 'ok', status: 'ok' },
    { name: 'redis', value: 'ok', status: 'ok' },
    { name: 'data-sync', value: 'retry 2/5', status: 'error' },
  ]

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'ok':
        return 'bg-[#7cb984]' // 이미지의 편안한 초록색
      case 'warn':
        return 'bg-[#ecb85c]' // 이미지의 차분한 노란빛/주황색
      case 'error':
        return 'bg-[#d96c6c]' // 이미지의 빨간색/분홍색
      default:
        return 'bg-[#7cb984]'
    }
  }

  return (
    <div className="flex h-full flex-col gap-3.5">
      <Card
        title="서버 상태"
        subtitle={`전체 7개 · 2029.31.12 03:00:00 updated`}
        className="flex-1"
      >
        <div className="mt-0.5 flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto pr-0.5">
          {services.map((s) => (
            <div
              key={s.name}
              className="flex flex-col gap-1.5 border-b border-gray-200 p-2.5 last:border-b-0"
            >
              <div className="flex items-center gap-2">
                <span className="text-ink flex-1 text-[12.5px] font-medium leading-tight -tracking-[0.1px]">
                  {s.name}
                </span>
                <span
                  className={cn(
                    'ml-auto inline-block h-2.5 w-2.5 shrink-0 rounded-full',
                    getStatusColor(s.status)
                  )}
                />
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card title="GPU 풀" className="flex-1">
        <div className="mt-2.5 flex min-h-0 flex-1 select-none flex-col gap-4 overflow-y-auto pr-0.5">
          {/* GPU 1 */}
          <div className="flex flex-col gap-2">
            <div className="flex justify-between font-mono text-[13px] font-semibold text-black">
              <span>A100 #1</span>
              <span>72%</span>
            </div>
            <div className="h-3 w-full overflow-hidden rounded-full border border-black bg-white p-px">
              <div className="h-full rounded-full bg-[#5b3fe6]" style={{ width: '72%' }} />
            </div>
          </div>

          {/* GPU 2 */}
          <div className="flex flex-col gap-2">
            <div className="flex justify-between font-mono text-[13px] font-semibold text-black">
              <span>A100 #2</span>
              <span>61%</span>
            </div>
            <div className="h-3 w-full overflow-hidden rounded-full border border-black bg-white p-px">
              <div className="h-full rounded-full bg-[#5b3fe6]" style={{ width: '61%' }} />
            </div>
          </div>
        </div>
      </Card>
    </div>
  )
}
