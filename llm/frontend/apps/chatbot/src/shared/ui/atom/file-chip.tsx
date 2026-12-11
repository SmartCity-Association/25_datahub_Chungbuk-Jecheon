'use client'

import { FileText, X, Loader2, AlertCircle } from 'lucide-react'

import { AttachedFile } from 'chat-sdk/types/chat'
import { cn } from '@/shared/utils/utils'

interface FileChipProps {
  file: AttachedFile
  onRemove: (id: string) => void
}

export function FileChip({ file, onRemove }: FileChipProps) {
  return (
    <div
      className={cn(
        'flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-xs',
        file.status === 'error'
          ? 'border-red-200 bg-red-50 text-red-700'
          : 'border-blue-200 bg-blue-50 text-blue-700'
      )}
    >
      {file.status === 'uploading' ? (
        <Loader2 className="size-3.5 shrink-0 animate-spin" />
      ) : file.status === 'error' ? (
        <AlertCircle className="size-3.5 shrink-0" />
      ) : (
        <FileText className="size-3.5 shrink-0" />
      )}
      <span className="max-w-[120px] truncate font-medium">{file.name}</span>
      <button
        onClick={() => onRemove(file.id)}
        className="ml-0.5 rounded-full p-0.5 transition-colors hover:bg-blue-200"
      >
        <X className="size-3" />
      </button>
    </div>
  )
}
