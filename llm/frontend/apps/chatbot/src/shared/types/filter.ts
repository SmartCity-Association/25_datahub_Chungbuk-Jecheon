import type { DataDocumentStatus } from '@/shared/enums/data-document-enum'

export type FilterParam = {
  keyword?: string | string[] | null
  status?: DataDocumentStatus | null
}
