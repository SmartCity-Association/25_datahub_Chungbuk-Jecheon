'use client'

import { useState } from 'react'

import { FileText, StickyNote } from 'lucide-react'
import { toast } from 'sonner'

import { adminChatFetch } from '@/auth/admin-chat-fetch'
import { exportErrorMessage } from '@/chat-admin/lib/export-error-message'
import { cn } from '@/lib/utils'
import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/shared/components/ui/dialog'

type ExportFormat = 'text' | 'pdf'

const FORMAT_LABEL: Record<ExportFormat, string> = {
  text: '텍스트 파일',
  pdf: 'PDF 문서',
}

type Props = {
  conversationId: string | null
  conversationTitle: string
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function ChatExportDialog({ conversationId, conversationTitle, open, onOpenChange }: Props) {
  const [format, setFormat] = useState<ExportFormat>('text')
  const [isPending, setIsPending] = useState(false)

  const handleExport = async () => {
    if (!conversationId) return
    setIsPending(true)
    try {
      const response = await adminChatFetch(`/api/chat/export/${conversationId}?format=${format}`)
      if (!response.ok) throw new Error(exportErrorMessage(response.status))
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `${conversationTitle || '대화'}.${format === 'pdf' ? 'pdf' : 'txt'}`
      document.body.appendChild(anchor)
      anchor.click()
      setTimeout(() => URL.revokeObjectURL(url), 0)
      anchor.remove()
      onOpenChange(false)
    } catch (error) {
      const reason = error instanceof Error && error.message ? error.message : ''
      toast.error(reason || '대화 내보내기에 실패했습니다.')
    } finally {
      setIsPending(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[420px]">
        <DialogHeader>
          <DialogTitle>대화 내보내기</DialogTitle>
          <DialogDescription>대화를 원하는 형식으로 다운로드합니다.</DialogDescription>
        </DialogHeader>

        <div className="grid grid-cols-2 gap-3 px-5 py-4">
          {(['pdf', 'text'] as const).map((option) => {
            const Icon = option === 'text' ? FileText : StickyNote
            const selected = format === option
            return (
              <button
                key={option}
                type="button"
                onClick={() => setFormat(option)}
                className={cn(
                  'flex w-full flex-col items-center justify-center gap-2.5 rounded-lg border-2 py-5 transition-colors',
                  selected
                    ? 'border-brand bg-brand-soft'
                    : 'border-hairline hover:border-brand hover:bg-brand-soft'
                )}
              >
                <div className="bg-brand-soft flex size-9 items-center justify-center rounded-md">
                  <Icon className="text-brand size-4" strokeWidth={1.7} />
                </div>
                <span className="text-ink text-[12.5px] font-medium">{FORMAT_LABEL[option]}</span>
              </button>
            )
          })}
        </div>

        <DialogFooter>
          <Button variant="secondary" size="sm" onClick={() => onOpenChange(false)}>
            취소
          </Button>
          <Button size="sm" onClick={handleExport} disabled={isPending || !conversationId}>
            {isPending ? '내보내는 중…' : '다운로드'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
