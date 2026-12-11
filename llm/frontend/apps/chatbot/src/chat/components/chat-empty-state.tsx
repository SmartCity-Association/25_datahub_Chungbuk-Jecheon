'use client'

export function EmptyState() {
  return (
    <div className="flex flex-col items-center gap-6 px-6">
      <div className="flex flex-col items-center gap-3">
        <h2 className="text-center text-xl font-semibold text-slate-800">무엇이 궁금하신가요?</h2>
        <p className="text-center text-sm text-slate-500">데이터 기반으로 정확한 답변을 드려요</p>
      </div>
    </div>
  )
}
