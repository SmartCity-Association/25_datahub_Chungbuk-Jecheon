import { FileQuestionIcon } from 'lucide-react'

import CsvIcon from '@/assets/icon/csv.svg'
import DocxIcon from '@/assets/icon/docx.svg'
import HtmlIcon from '@/assets/icon/html.svg'
import HwpIcon from '@/assets/icon/hwp.svg'
import JsonIcon from '@/assets/icon/json.svg'
import PdfIcon from '@/assets/icon/pdf.svg'
import TxtIcon from '@/assets/icon/txt.svg'
import XlsxIcon from '@/assets/icon/xlsx.svg'
import { normalizeFileExtension } from '@/shared/utils/file-util'
import { cn } from '@/shared/utils/utils'

export type FileIconProps = {
  extension:
    | 'pdf'
    | 'hwp'
    | 'hwpx'
    | 'txt'
    | 'docx'
    | 'doc'
    | 'csv'
    | 'json'
    | 'xls'
    | 'xlsx'
    | 'html'
    | string
  className?: string
}

export const FileIcon = ({ extension, className }: FileIconProps) => {
  const _extension = normalizeFileExtension(extension)

  if (_extension.match(/^pdf$/i)) {
    return <PdfIcon className={cn('inline size-5', className)} />
  }

  if (_extension.match(/^hwpx?$/i)) {
    return <HwpIcon className={cn('inline size-5', className)} />
  }

  if (_extension.match(/^docx?$/i)) {
    return <DocxIcon className={cn('inline size-5', className)} />
  }

  if (_extension.match(/^csv$/i)) {
    return <CsvIcon className={cn('inline size-5', className)} />
  }

  if (_extension.match(/^json$/i)) {
    return <JsonIcon className={cn('inline size-5', className)} />
  }

  if (_extension.match(/^xlsx?$/i)) {
    return <XlsxIcon className={cn('inline size-5', className)} />
  }

  if (_extension.match(/^html$/i)) {
    return <HtmlIcon className={cn('inline size-5', className)} />
  }

  if (_extension.match(/^txt$/i)) {
    return <TxtIcon className={cn('inline size-5', className)} />
  }

  return <FileQuestionIcon size={20} className={className} />
}
