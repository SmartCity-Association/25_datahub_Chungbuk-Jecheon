import chunk from 'lodash/chunk'

import { ErrorCode } from '@/shared/errors'
import { ChatFileUploadStatus } from 'chat-sdk/enums/chat-file-attachment-enum'

export async function* uploadFilesBatchSequential<
  T extends { results: { success: boolean; error?: ErrorCode }[] },
>(
  files: { id: string; file: File }[],
  uploadFn: (files: File[]) => Promise<T>,
  batchSize = 10
): AsyncGenerator<{ id: string; status: ChatFileUploadStatus; errorMessage?: string }[]> {
  for (const batch of chunk(files, batchSize)) {
    try {
      yield batch.map(({ id }) => ({ id, status: ChatFileUploadStatus.Uploading }))

      yield await uploadFn(batch.map(({ file }) => file)).then(({ results }) => {
        return results.map((result, index) => ({
          id: batch[index].id,
          status: result.success ? ChatFileUploadStatus.Success : ChatFileUploadStatus.Error,
          errorCode: result.error,
        }))
      })
    } catch {
      yield batch.map(({ id }) => ({
        id,
        status: ChatFileUploadStatus.Error,
        errorMessage: '알 수 없는 이유로 파일 업로드에 실패했습니다.',
      }))
    }
  }
}
