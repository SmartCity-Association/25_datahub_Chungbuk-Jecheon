'use client'

import { ChatFileCard } from './chat-file-card'
import { useChatPromptInputContext } from './chat-prompt-input-context'
import { ChatFileUploadStatus } from 'chat-sdk/enums/chat-file-attachment-enum'

export const ChatPromptInputFileList = () => {
  const {
    entries,
    removeFile,
    isUploadingAny,
    props: { uploadStatus },
  } = useChatPromptInputContext()

  if (entries.length === 0) return null

  return (
    <div className="flex flex-col gap-2 border-b border-zinc-100 px-[14px] py-3">
      <div className="flex flex-wrap gap-3">
        {entries.map((entry) => (
          <ChatFileCard
            key={entry.id}
            file={entry.file}
            onRemove={() => removeFile(entry.id)}
            loading={isUploadingAny}
          />
        ))}
      </div>

      {/* 업로드 상태 텍스트 */}
      {uploadStatus && uploadStatus !== ChatFileUploadStatus.Idle && (
        <div className="pl-1 text-[12px] font-medium">
          {uploadStatus === ChatFileUploadStatus.Uploading && (
            <span className="text-blue-500">파일을 업로드하는 중입니다...</span>
          )}
          {uploadStatus === ChatFileUploadStatus.Queued && (
            <span className="text-amber-500">업로드 대기 중입니다...</span>
          )}
          {uploadStatus === ChatFileUploadStatus.Processing && (
            <span className="text-blue-500">파일을 처리하는 중입니다...</span>
          )}
          {uploadStatus === ChatFileUploadStatus.Completed && (
            <span className="text-green-500">업로드 성공</span>
          )}
          {uploadStatus === ChatFileUploadStatus.Failed && (
            <span className="text-red-500">업로드 실패</span>
          )}
        </div>
      )}
    </div>
  )
}
