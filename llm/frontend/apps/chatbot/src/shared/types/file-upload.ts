import type { ErrorCodeType as ErrorCode } from '@/shared/errors'
import type { FileMeta } from '@/shared/types/file-meta'

export type FileUploadSuccessResult = { success: true; file_meta: FileMeta }
export type FileUploadFailResult = { success: false; error_code: ErrorCode }

export type FileUploadResult = FileUploadSuccessResult | FileUploadFailResult
