import type { ReactNode } from 'react'

/** 등록 다이얼로그의 입력 묶음 머리글. 파일 갈래와 데이터마트 갈래가 같이 쓴다. */
export function RegisterField({
  label,
  required,
  hint,
  children,
}: {
  label: string
  required?: boolean
  hint?: string
  children: ReactNode
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-center gap-1">
        {/* 실제 컨트롤이 버튼·복합 입력이라 label 대신 텍스트로 둔다.
            개별 입력의 이름은 각자 aria-label로 붙어 있다. */}
        <span className="text-ink text-[12px] font-medium">{label}</span>
        {required && <span className="text-brand text-xs">*</span>}
        {hint && <span className="text-ink-faint ml-auto text-[11px]">{hint}</span>}
      </div>
      {children}
    </div>
  )
}
