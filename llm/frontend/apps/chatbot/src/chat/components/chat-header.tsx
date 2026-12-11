import { FileText, MessageSquare } from 'lucide-react'

import { ChatSessionType } from 'chat-sdk/enums/chat-session-enum'
import { useConversationFiles } from 'chat-sdk/hooks/use-conversation-files'

import { ChatConversationActionDialog } from './chat-conversation-action-dialog'
import { useChatStreaming } from 'chat-sdk/providers/chat-streaming-provider'

export function ChatHeader() {
  const { conversation } = useChatStreaming()
  const isDocument = conversation?.type === ChatSessionType.Document

  // 문서 모드에서만 업로드된 파일 개수 조회
  const { data: conversationFiles } = useConversationFiles(
    isDocument ? conversation?.id : undefined
  )
  const uploadedFileCount = conversationFiles?.total ?? 0

  return (
    <header className="flex items-center justify-between border-b border-[#f0f0f0] bg-white px-7 py-3.5">
      <div className="flex items-center gap-1.5 text-[14px] font-medium tracking-[-0.2px] text-zinc-900">
        {isDocument ? (
          <FileText className="size-4 shrink-0 text-slate-400" />
        ) : (
          <MessageSquare className="size-4 shrink-0 text-slate-400" />
        )}
        <div className="flex flex-col">
          {conversation?.title}
          {isDocument && uploadedFileCount > 0 && (
            <span className="text-[13px] font-normal text-zinc-400">
              {uploadedFileCount}건의 문서가 업로드됨
            </span>
          )}
        </div>
      </div>
      <div className="flex gap-1">
        {conversation && (
          <ChatConversationActionDialog
            conversation={conversation}
            popoverId={`header-${conversation.id}`}
            showExport
            redirectOnDelete
          />
        )}
      </div>
    </header>
  )
}
