export const ACCEPTED_DOCUMENT_TYPES = [
  '.pdf',
  '.docx',
  '.hwpx',
  '.hwp',
  '.txt',
  '.csv',
  '.xlsx',
  '.xls',
] as const

export type ChatDocumentType = (typeof ACCEPTED_DOCUMENT_TYPES)[number]

export const MAX_TOTAL_FILE_SIZE = 100 * 1024 * 1024 // 100MB
export const MAX_SINGLE_FILE_SIZE = 30 * 1024 * 1024 // 30MB
export const MAX_FILES_PER_REQUEST = 5
