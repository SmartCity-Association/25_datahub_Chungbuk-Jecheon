import type { PropsWithChildren } from 'react'

import type { FileDownloadInputDto } from '@/schemas/file/file-schema'
import { makeFileDownloadUrl } from '@/shared/utils/file-download-util'
import { cn } from '@/shared/utils/utils'


export type FileDownloadLinkProps = {
  type: FileDownloadInputDto['type']
  filepath: string | undefined
  filename?: string
  className?: string
}

export const FileDownloadLink = ({
  type,
  filepath,
  filename,
  className: classNameProp,
  children,
}: PropsWithChildren<FileDownloadLinkProps>) => {
  const className = cn('align-middle text-sm', classNameProp)

  if (filepath) {
    return (
      <a
        href={makeFileDownloadUrl(type, filepath, filename)}
        target="_blank"
        rel="noopener"
        className={className}
        onClick={(e) => {
          e.stopPropagation()
        }}
      >
        {children}
      </a>
    )
  }

  return <span className={className}>{children}</span>
}
