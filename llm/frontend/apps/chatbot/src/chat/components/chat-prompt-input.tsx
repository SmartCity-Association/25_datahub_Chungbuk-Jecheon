'use client'

import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'

import trim from 'lodash/trim'
import { toast } from 'sonner'

import { ChatFileAttachmentActionType } from 'chat-sdk/enums/chat-file-attachment-enum'
import {
  createChatFileAttachmentEntries,
  useChatFileAttachments,
  validateChatFileAttachments,
} from 'chat-sdk/hooks/use-chat-file-attachments'
import { documentConversationService } from 'chat-sdk/services/document-conversation-service'
import type { ChatFileAttachmentEntry } from 'chat-sdk/types/chat-file-attachment'
import { ChatSessionFile } from 'chat-sdk/types/chat-session'
import type { UploadJobStatus } from 'chat-sdk/types/document'
import { ACCEPTED_DOCUMENT_TYPES } from 'chat-sdk/enums/file-upload-enum'
import { fileAttachmentState } from 'chat-sdk/lib/file-attachment-state'
import { isEmpty } from 'chat-sdk/utils/primitive-util'
import { cn } from '@/shared/utils/utils'

import {
  ChatPromptInputFileButton,
  ChatPromptInputSubmitActions,
} from './chat-prompt-input-actions'
import { ChatPromptInputContext } from './chat-prompt-input-context'
import { ChatPromptInputFileList } from './chat-prompt-input-file-list'
import { ChatPromptInputTextarea } from './chat-prompt-input-textarea'
import { ChatConversationType } from 'chat-sdk/enums/chat-session-enum'

export type ChatPromptInputRef = {
  clear: () => void
  clearPendingFiles: () => void
  attachDocumentIds: (results: { entryId: string; documentId: string }[]) => void
  markUploadFailed: (entryIds: string[]) => void
}

export type ChatPromptInputProps = {
  type: ChatConversationType
  maxFileCount?: number
  className?: string
  textarea?: { className?: string }
  placeholder?: string
  onSubmit?: (value: string, files: File[]) => void
  onSendMessage?: (query: string, files: ChatSessionFile[]) => void
  onStopButtonClick?: () => void
  onFilesChange?: (entries: ChatFileAttachmentEntry[]) => void
  disabled?: boolean
  fileButtonDisabled?: boolean
  loading?: boolean
  stoppable?: boolean
  isStreaming: boolean
  conversationId?: string
  uploadStatus?: UploadJobStatus
}

const ChatPromptInputRoot = forwardRef<ChatPromptInputRef, ChatPromptInputProps>((props, ref) => {
  const {
    className,
    disabled = false,
    loading,
    maxFileCount,
    conversationId,
    onFilesChange,
    onSubmit,
  } = props

  const [value, setValue] = useState('')
  const [isVoiceActive, setIsVoiceActive] = useState(false)
  const { entries, isUploadingAny, dispatch } = useChatFileAttachments()
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  // 결정 사항: 업로드 중에는 텍스트 입력/파일 추가/취소 전체 잠금
  const inputDisabled = disabled || !!loading || isVoiceActive || isUploadingAny
  const isValueEmpty = isEmpty(trim(value, ' \n'))

  useEffect(() => {
    fileAttachmentState.setHasFiles(entries.length > 0)
    return () => fileAttachmentState.setHasFiles(false)
  }, [entries.length])

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const filteredFiles = Array.from(e.target.files ?? []).filter((file) =>
      ACCEPTED_DOCUMENT_TYPES.some((format) => file.name.toLowerCase().endsWith(format))
    )
    e.target.value = '' // 같은 파일 재선택 가능하도록 설정
    if (filteredFiles.length === 0) return

    const validation = validateChatFileAttachments(filteredFiles, entries, maxFileCount)
    if (!validation.valid) {
      toast.warning(validation.message)
      return
    }

    const newEntries = createChatFileAttachmentEntries(filteredFiles)
    dispatch({ type: ChatFileAttachmentActionType.FilesAdded, entries: newEntries })
    onFilesChange?.(newEntries)
  }

  const removeFile = async (entryId: string) => {
    const entry = entries.find((e) => e.id === entryId)
    dispatch({ type: ChatFileAttachmentActionType.FileRemoved, entryId })

    if (entries.filter((e) => e.id !== entryId).length === 0) {
      onFilesChange?.([])
    }
    if (conversationId && entry?.documentId) {
      await documentConversationService.deleteDocumentFile(conversationId, entry.documentId)
    }
  }

  const handleSubmit = () => {
    if (isValueEmpty) return
    onSubmit?.(
      value,
      entries.map((entry) => entry.file)
    )
  }

  useImperativeHandle(
    ref,
    () => ({
      clear: () => {
        setValue('')
        dispatch({ type: ChatFileAttachmentActionType.Reset })
      },
      clearPendingFiles: () => {
        entries
          .filter((entry) => entry.status === 'uploading')
          .forEach((entry) =>
            dispatch({ type: ChatFileAttachmentActionType.FileRemoved, entryId: entry.id })
          )
      },
      attachDocumentIds: (results) => {
        results.forEach(({ entryId, documentId }) =>
          dispatch({ type: ChatFileAttachmentActionType.FileUploaded, entryId, documentId })
        )
      },
      markUploadFailed: (entryIds) => {
        entryIds.forEach((entryId) =>
          dispatch({ type: ChatFileAttachmentActionType.FileUploadedFailed, entryId })
        )
      },
    }),
    [entries, dispatch]
  )

  return (
    <ChatPromptInputContext.Provider
      value={{
        value,
        setValue,
        entries,
        isUploadingAny,
        isVoiceActive,
        setIsVoiceActive,
        inputDisabled,
        isValueEmpty,
        textareaRef,
        fileInputRef,
        handleFileChange,
        handleSubmit,
        removeFile,
        props,
      }}
    >
      <div className={cn('border-t border-[#f0f0f0] bg-white pt-3', className)}>
        <div className="flex flex-col gap-0 rounded-xl border border-zinc-200 bg-white shadow-[0_1px_2px_rgba(0,0,0,0.02)]">
          <ChatPromptInputFileList />
          <div className="flex items-end gap-2 p-2.5 pl-[14px]">
            <ChatPromptInputFileButton />
            <ChatPromptInputTextarea />
            <ChatPromptInputSubmitActions />
          </div>
        </div>
        <div className="mt-2 text-center text-[11px] text-zinc-400">
          <p>AI가 생성한 답변은 실제와 다를 수 있으니 중요한 정보는 반드시 확인해 주세요.</p>
        </div>
      </div>
    </ChatPromptInputContext.Provider>
  )
})

ChatPromptInputRoot.displayName = 'ChatPromptInput.Root'

export const ChatPromptInput = Object.assign(ChatPromptInputRoot, {
  FileList: ChatPromptInputFileList,
  Textarea: ChatPromptInputTextarea,
  FileButton: ChatPromptInputFileButton,
  SubmitActions: ChatPromptInputSubmitActions,
})
