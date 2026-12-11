'use client'
import { useState } from 'react'

import clsx from 'clsx'
import { FileText, StickyNote } from 'lucide-react'

import { chatPaths } from 'chat-sdk/config/chat-paths'

import FileDownloadIcon from '@/assets/icon/download.svg'
import { ErrorCode, showErrorToast } from '@/shared/errors'
import { Button } from '@/shared/ui/atom/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/shared/ui/atom/dialog'
import { Spinner } from '@/shared/ui/atom/spinner'

type FileFormatType = 'text' | 'pdf'

const FORMAT_DESCRIPTIONS: Record<FileFormatType, string> = {
  text: '텍스트 파일',
  pdf: 'PDF 문서',
}

export type ChatExportModalDialogProps = {
  conversationId: string
  conversationTitle: string
  open?: boolean
  onOpenChange?: (open: boolean) => void
}

export const ChatExportModalDialog = ({
  conversationId,
  conversationTitle,
  open: controlledOpen,
  onOpenChange: onControlledOpenChange,
}: ChatExportModalDialogProps) => {
  const isControlled = controlledOpen !== undefined
  const [internalOpen, setInternalOpen] = useState(false)
  const [selectedFormat, setSelectedFormat] = useState<FileFormatType>('text')
  const [isPending, setIsPending] = useState(false)

  const isOpen = isControlled ? controlledOpen : internalOpen

  const handleOpenChange = (open: boolean) => {
    if (!open) setSelectedFormat('pdf')
    if (isControlled) {
      onControlledOpenChange?.(open)
    } else {
      setInternalOpen(open)
    }
  }

  const handleConversationExport = async () => {
    setIsPending(true)
    try {
      const params = new URLSearchParams({ format: selectedFormat })
      const response = await fetch(chatPaths.export(conversationId, params.toString()))

      if (!response.ok) throw new Error(`${response.status}`)

      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${conversationTitle}.${selectedFormat === 'pdf' ? 'pdf' : 'txt'}`
      document.body.appendChild(a)
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 0)
      a.remove()
      handleOpenChange(false)
    } catch {
      showErrorToast(ErrorCode.CHAT_EXPORT_FAILED)
    } finally {
      setIsPending(false)
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={handleOpenChange}>
      {!isControlled && (
        <DialogTrigger asChild>
          <Button variant="ghost" size="fit">
            <FileDownloadIcon className="size-5" />
          </Button>
        </DialogTrigger>
      )}
      <DialogContent className="bg-white">
        <DialogHeader>
          <DialogTitle className="flex space-x-1">
            <FileDownloadIcon className="[&_path]:stroke-blue !size-6" />
            <span className="text-[16px]">대화 내보내기</span>
          </DialogTitle>
          <DialogDescription>대화를 원하는 형식으로 다운로드할 수 있어요.</DialogDescription>
        </DialogHeader>

        <div className="grid grid-cols-2 gap-3">
          <FileFormatCard
            formatType="pdf"
            selected={selectedFormat === 'pdf'}
            onSelect={setSelectedFormat}
          />
          <FileFormatCard
            formatType="text"
            selected={selectedFormat === 'text'}
            onSelect={setSelectedFormat}
          />
        </div>

        <Button
          className="bg-primary text-primary-foreground hover:bg-primary/90 h-10"
          onClick={handleConversationExport}
          disabled={isPending}
        >
          {isPending ? <Spinner size="sm" variant="foreground" /> : `다운로드`}
        </Button>
      </DialogContent>
    </Dialog>
  )
}

const FileFormatCard = ({
  formatType,
  onSelect,
  selected,
}: {
  formatType: FileFormatType
  onSelect: (formatType: FileFormatType) => void
  selected?: boolean
}) => {
  return (
    <button
      onClick={() => onSelect(formatType)}
      className={clsx(
        'flex w-full flex-col items-center justify-center gap-3 rounded-lg border-2 py-5',
        selected
          ? 'border-primary bg-accent-soft'
          : 'border-primary/30 bg-transparent hover:border-primary hover:bg-accent-soft'
      )}
    >
      <div className="flex size-10 items-center justify-center rounded-md bg-[#dbeafe]">
        {formatType === 'text' ? (
          <FileText color="rgb(var(--primary))" size={16} />
        ) : (
          <StickyNote color="rgb(var(--primary))" size={16} />
        )}
      </div>
      <span className="text-[13px] font-medium text-slate-700">
        {FORMAT_DESCRIPTIONS[formatType]}
      </span>
    </button>
  )
}
