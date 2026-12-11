'use client'

import { Mic } from 'lucide-react'

// 마이크 소리 크기와 연동하지 않는 고정 애니메이션이다. Web Speech API는 입력 음량을 주지 않는다.
const RIPPLE_DELAYS_MS = [0, 500, 1000]

type Props = {
  label: string
  /** 변환 중에는 소리를 듣지 않으므로 파동을 멈춘다. */
  animated: boolean
}

/** 음성 입력 중임을 채팅 영역 가운데에 보여준다. 아래 중지 버튼을 가리지 않도록 클릭을 통과시킨다. */
export function ChatVoiceIndicator({ label, animated }: Props) {
  return (
    <div
      role="status"
      className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center"
    >
      <div className="bg-surface shadow-pop animate-fade-in flex flex-col items-center gap-9 rounded-xl px-12 pb-6 pt-10">
        <div className="relative flex size-16 items-center justify-center">
          {animated
            ? RIPPLE_DELAYS_MS.map((delay) => (
                <span
                  key={delay}
                  data-testid="voice-ripple"
                  className="bg-brand absolute inset-0 rounded-full opacity-30 motion-safe:animate-[ping_1.5s_cubic-bezier(0,0,0.2,1)_infinite]"
                  style={{ animationDelay: `${delay}ms` }}
                />
              ))
            : null}
          <span className="bg-brand shadow-cta relative flex size-16 items-center justify-center rounded-full">
            <Mic className="size-7 text-white" strokeWidth={1.8} />
          </span>
        </div>
        <span className="text-ink text-[13px] font-medium">{label}</span>
      </div>
    </div>
  )
}
