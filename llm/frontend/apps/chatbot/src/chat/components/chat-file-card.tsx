import { XIcon } from 'lucide-react'

import { FileIcon } from '@/shared/ui/common/file-icon'
import { formatFileSize } from '@/shared/utils/file-util'

export type ChatFileCardProps = {
  file: File
  onRemove: () => void
  loading?: boolean
}

export const ChatFileCard = ({ file, onRemove, loading }: ChatFileCardProps) => {
  const { name, size } = file

  return (
    <div className="group relative flex min-w-[200px] max-w-[240px] items-center gap-2 rounded-lg border bg-zinc-100/50 px-3 py-2 transition-all hover:bg-zinc-100/80">
      <div className="shrink-0">
        <FileIcon extension={name.toLowerCase().split('.').pop() ?? ''} />
      </div>

      <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
        <div className="truncate text-[13px] font-medium text-zinc-900" title={name}>
          {name}
        </div>
        <div className="shrink-0 text-[11px] leading-none text-zinc-500">
          {formatFileSize(size)}
        </div>
      </div>

      {/* hover시 삭제 버튼 노출. 업로드 중(loading)에는 삭제 불가 */}
      {!loading && (
        <button
          onClick={onRemove}
          disabled={loading}
          className="absolute right-1.5 top-1.5 hidden size-5 items-center justify-center rounded-full border border-zinc-200 bg-white shadow-sm transition-colors hover:bg-zinc-50 group-hover:flex"
          aria-label="Remove file"
        >
          <XIcon size={12} className="text-zinc-500" />
        </button>
      )}
    </div>
  )
}
