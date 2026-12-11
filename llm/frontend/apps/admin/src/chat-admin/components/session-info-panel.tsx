import { Download } from 'lucide-react'

import type { SessionInfo } from '../types'

type Props = {
  session: SessionInfo
  /**
   * 내보내기 다이얼로그를 연다. 포맷(PDF/텍스트) 선택은 다이얼로그가 담당하므로
   * 여기서는 버튼 하나만 둔다(패널 헤더에 있던 다운로드 버튼과 같은 동작).
   */
  onExport?: () => void
  exportDisabled?: boolean
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between text-[12px]">
      <span className="text-ink-muted">{label}</span>
      <span className="text-ink font-mono">{value}</span>
    </div>
  )
}

export function SessionInfoPanel({ session, onExport, exportDisabled }: Props) {
  return (
    <div className="border-hairline bg-surface flex flex-col rounded-[10px] border px-3.5 pb-3.5 pt-3">
      <div className="text-ink text-[13px] font-semibold -tracking-[0.2px]">세션 정보</div>
      <div className="mt-2.5 flex flex-col gap-[7px]">
        <InfoRow label="사용자 ID" value={session.userId} />
        <InfoRow label="세션 ID" value={session.sessionId} />
        <InfoRow label="시작 시각" value={session.startedAt} />
        <InfoRow label="세션 유형" value={session.conversationType} />
      </div>
      <div className="mt-3 flex">
        <button
          type="button"
          disabled={exportDisabled}
          onClick={() => onExport?.()}
          className="border-hairline bg-surface text-ink-muted hover:bg-surface-muted flex h-[30px] w-full items-center justify-center gap-1.5 rounded-[7px] border text-[12px] transition-colors disabled:opacity-40"
        >
          <Download className="h-[13px] w-[13px]" strokeWidth={1.7} />
          내보내기
        </button>
      </div>
    </div>
  )
}
