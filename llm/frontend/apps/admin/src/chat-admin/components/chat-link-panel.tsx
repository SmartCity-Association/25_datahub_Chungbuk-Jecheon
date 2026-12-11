'use client'

import { useState } from 'react'

import { ArrowUpRight, Link2, ShieldAlert } from 'lucide-react'

import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from '@/shared/components/ui/dialog'

import type { ExtractedLink } from '../lib/extract-links'

type Props = {
  links: ExtractedLink[]
}

function hostnameOf(url: string): string {
  try {
    return new URL(url).hostname
  } catch {
    return url
  }
}

/**
 * 외부 사이트 이동 확인 창. 문구는 대민 챗봇의 링크 미리보기 카드
 * (apps/chatbot chat/components/link-preview-card.tsx)와 맞춘다.
 */
function ExternalLinkDialog({
  link,
  onClose,
}: {
  link: ExtractedLink | null
  onClose: () => void
}) {
  const handleConfirm = () => {
    if (link) window.open(link.url, '_blank', 'noopener,noreferrer')
    onClose()
  }

  return (
    <Dialog open={link !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="max-w-[420px]" showClose={false}>
        <div className="flex flex-col gap-3 px-5 pb-4 pt-5">
          <div className="flex items-center gap-1.5">
            <ShieldAlert className="text-ink size-[18px]" strokeWidth={2} aria-hidden />
            <DialogTitle>외부 사이트로 이동합니다</DialogTitle>
          </div>
          <DialogDescription className="text-ink-muted text-[12.5px] leading-relaxed">
            이 링크는 서비스 외부의 웹사이트로 연결됩니다.
            <br />
            이동하시겠습니까?
          </DialogDescription>
        </div>
        <div className="border-hairline bg-surface-muted flex justify-end gap-2 border-t px-5 py-3">
          <Button variant="outline" onClick={onClose}>
            취소
          </Button>
          <Button onClick={handleConfirm}>이동</Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

/** 답변 본문에서 꺼낸 링크를 rich 블록과 같은 패널 모양으로 모아 보여 준다. */
export function ChatLinkPanel({ links }: Props) {
  const [pending, setPending] = useState<ExtractedLink | null>(null)

  if (links.length === 0) return null

  return (
    <div className="border-hairline bg-surface-muted flex flex-col gap-2.5 rounded-xl border px-4 py-3.5">
      <div className="flex items-center gap-2">
        <Link2 className="text-brand-700 size-4" strokeWidth={2} aria-hidden />
        <p className="text-ink text-[13.5px] font-semibold">관련 링크</p>
      </div>
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {links.map((link) => (
          <li key={link.url}>
            <button
              type="button"
              onClick={() => setPending(link)}
              aria-label={`${link.label} 외부 링크 열기`}
              className="border-hairline bg-surface hover:border-brand-200 flex w-full items-center gap-3 rounded-lg border px-3.5 py-2.5 text-left transition-colors"
            >
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="text-ink truncate text-[13px] font-semibold">{link.label}</span>
                <span className="text-ink-subtle truncate text-[11.5px]">
                  {hostnameOf(link.url)}
                </span>
              </span>
              <ArrowUpRight
                className="text-brand-700 size-3.5 shrink-0"
                strokeWidth={2}
                aria-hidden
              />
            </button>
          </li>
        ))}
      </ul>
      <ExternalLinkDialog link={pending} onClose={() => setPending(null)} />
    </div>
  )
}
