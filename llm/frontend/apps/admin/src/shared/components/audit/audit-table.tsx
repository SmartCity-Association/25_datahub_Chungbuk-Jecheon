'use client'

import { Fragment, useState } from 'react'

import { ChevronRight } from 'lucide-react'

import { AuditLog } from '@/audit/types'
import { formatDateTime } from '@/shared/utils/format-date'

function actionColor(action: string): string {
  if (action.includes('delete') || action.includes('disable')) return 'bg-red-100 text-red-700'
  if (action.includes('upload') || action.includes('create') || action.includes('restore'))
    return 'bg-emerald-100 text-emerald-700'
  if (action.includes('update') || action.includes('metadata') || action.includes('activate'))
    return 'bg-blue-100 text-blue-700'
  if (action.includes('login')) return 'bg-purple-100 text-purple-700'
  if (action.includes('reindex') || action.includes('reconcile') || action.includes('preview'))
    return 'bg-amber-100 text-amber-700'
  return 'bg-gray-100 text-gray-700'
}

export function AuditTable({ logs }: { logs: AuditLog[] }) {
  const [expandedId, setExpandedId] = useState<string | null>(null)

  const toggle = (id: string) => setExpandedId((prev) => (prev === id ? null : id))

  return (
    <div className="border-hairline bg-surface rounded-[9px]  shadow-sm">
      <table className="w-full text-left text-[13px]">
        <thead>
          <tr className="border-hairline text-ink-faint border-b">
            <th className="w-8 px-3 py-3.5" />
            <th className="px-5 py-3.5 font-semibold">동작 (Action)</th>
            <th className="px-5 py-3.5 font-semibold">리소스</th>
            <th className="px-5 py-3.5 font-semibold">사용자</th>
            <th className="px-5 py-3.5 text-right font-semibold">발생 일시</th>
          </tr>
        </thead>
        <tbody className="divide-hairline divide-y">
          {logs.map((log) => {
            const isExpanded = expandedId === log.id
            const hasMetadata = Object.keys(log.metadata).length > 0

            return (
              // key 는 map 이 만드는 최상위 자식(Fragment)에 있어야 한다.
              // 안쪽 <tr> 에 붙어 있어서 React가 "unique key" 경고를 냈다.
              <Fragment key={log.id}>
                <tr
                  className="hover:bg-surface-muted/50 cursor-pointer transition-colors"
                  onClick={() => hasMetadata && toggle(log.id)}
                >
                  <td className="px-3 py-3.5">
                    {hasMetadata && (
                      <ChevronRight
                        className={`text-ink-faint size-4 transition-transform duration-200 ${isExpanded ? 'rotate-90' : ''}`}
                        strokeWidth={2}
                      />
                    )}
                  </td>
                  <td className="px-5 py-3.5">
                    <span
                      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${actionColor(log.action)}`}
                    >
                      {log.action}
                    </span>
                  </td>
                  <td className="px-5 py-3.5">
                    <div className="text-ink font-medium capitalize">{log.resource_type}</div>
                    <div
                      className="text-ink-faint max-w-[160px] truncate font-mono text-[11px]"
                      title={log.resource_id || ''}
                    ></div>
                  </td>
                  <td className="px-5 py-3.5">
                    <div className="text-ink ">
                      {log.actor_role || '-'} · {log.ip_address || '-'}
                    </div>
                    <div className="text-ink-faint text-[11px]">
                      {log.actor_user_id || 'System'}
                    </div>
                  </td>
                  <td className="text-ink-muted px-5 py-3.5 text-right text-[12px] tabular-nums">
                    {formatDateTime(log.created_at)}
                  </td>
                </tr>
                {isExpanded && (
                  <tr className="bg-surface-muted/40">
                    <td />
                    <td colSpan={4} className="px-5 py-4">
                      <div className="text-ink-faint mb-1.5 text-[11px] font-semibold uppercase tracking-wide">
                        Metadata
                      </div>
                      <pre className="text-ink bg-surface border-hairline max-h-60 overflow-auto rounded-md border p-3 text-[11.5px] leading-relaxed">
                        {JSON.stringify(log.metadata, null, 2)}
                      </pre>
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
          {logs.length === 0 && (
            <tr>
              <td colSpan={5} className="text-ink-muted py-10 text-center">
                조회된 감사 로그가 없습니다.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
}
