'use client'

import { useEffect, useMemo, useRef, useState } from 'react'

import { useQueryClient } from '@tanstack/react-query'
import { v4 as uuidv4 } from 'uuid'

import { ChatSessionType } from 'chat-sdk/enums/chat-session-enum'
import { AutoScrollProvider, AutoScrollProviderRef } from '@/chat/providers/auto-scroll-provider'
import { useChatReadinessContext } from 'chat-sdk/providers/chat-readiness-provider'
import { useChatStreaming } from 'chat-sdk/providers/chat-streaming-provider'
import {
  documentConversationService,
  FileCountExceededError,
} from 'chat-sdk/services/document-conversation-service'
import type { UploadJobStatus } from 'chat-sdk/types/document'
import { ErrorCode, showErrorToast } from '@/shared/errors'
import { Skeleton } from '@/shared/ui/atom/skeleton'

import { ChatAvailabilityNotice } from './chat-availability-notice'
import { ChatErrorMessage } from './chat-error-message'
import { ChatHeader } from './chat-header'
import { ChatPromptInput, ChatPromptInputRef } from './chat-prompt-input'
import { ChatThread } from './chat-thread'
import { PromptButtonOptions } from './prompt-button-options'
import { selectSurfacedButton } from 'chat-sdk/lib/select-surfaced-button'
import { ChatFileAttachmentEntry } from 'chat-sdk/types/chat-file-attachment'

export function ChatContainer({
  isMessageLoading,
  onTopReached,
  isFetchingNextPage,
}: {
  isMessageLoading?: boolean
  onTopReached?: () => void
  hasNextPage?: boolean
  isFetchingNextPage?: boolean
}) {
  const autoScrollRef = useRef<AutoScrollProviderRef>(null)
  const inputRef = useRef<ChatPromptInputRef>(null)

  const hasInitialScrolledRef = useRef(false)
  const { isReady, viewStatus, isFetching, refetch } = useChatReadinessContext()

  const queryClient = useQueryClient()
  const {
    isStreaming,
    isDraining,
    threads,
    requestChatStreaming,
    abortChatStreaming,
    conversation,
  } = useChatStreaming()
  const shouldShowPromptInput = isReady || isStreaming
  const isDocumentMode = conversation?.type === ChatSessionType.Document

  const [uploadJobStatus, setUploadJobStatus] = useState<UploadJobStatus>('idle')
  const prevUploadJobStatusRef = useRef<UploadJobStatus>('idle')
  const pollingAbortRef = useRef<AbortController | null>(null)

  // 이번 세션에서 업로드했지만 아직 질의하지 않은 파일의 document_id 누적
  const unsentDocumentIdsRef = useRef<string[]>([])
  // 언마운트 시 stale 클로저 방지를 위한 conversation id 미러
  const conversationIdRef = useRef<string | undefined>(conversation?.id)
  conversationIdRef.current = conversation?.id

  const surfacedButton = useMemo(() => selectSurfacedButton(threads), [threads])
  const [dismissedButtonReqId, setDismissedButtonReqId] = useState<string | null>(null)

  const handleButtonOptionSelect = (text: string) => {
    if (!isReady) return
    autoScrollRef.current?.switchAutoScroll(true)
    requestChatStreaming({ query: text })
    requestAnimationFrame(() => {
      autoScrollRef.current?.scrollToBottomEnd({ behavior: 'smooth' })
    })
  }

  useEffect(() => {
    return () => {
      pollingAbortRef.current?.abort()

      // 질의 없이 벗어날 때 이번 세션에서 업로드된 파일 삭제
      const conversationId = conversationIdRef.current
      const unsentDocumentIds = unsentDocumentIdsRef.current
      if (conversationId && unsentDocumentIds.length > 0) {
        documentConversationService.discardUnsentFiles(conversationId, unsentDocumentIds)
      }
    }
  }, [])

  useEffect(() => {
    if (threads.length > 0 && !hasInitialScrolledRef.current) {
      hasInitialScrolledRef.current = true
      requestAnimationFrame(() => {
        autoScrollRef.current?.scrollToBottomEnd({ behavior: 'instant' })
      })
    }
  }, [threads.length])

  const handleFilesChange = async (entries: ChatFileAttachmentEntry[]) => {
    if (!isReady) return
    if (entries.length === 0) {
      pollingAbortRef.current?.abort()
      pollingAbortRef.current = null

      // 업로드했던 파일을 전부 제거하면 서버에서도 삭제
      const conversationId = conversation?.id
      const unsentDocumentIds = unsentDocumentIdsRef.current
      if (conversationId && unsentDocumentIds.length > 0) {
        documentConversationService.discardUnsentFiles(
          conversationId,
          unsentDocumentIds,
          queryClient
        )
      }
      unsentDocumentIdsRef.current = []

      setUploadJobStatus('idle')
      return
    }

    if (!conversation?.id) return

    pollingAbortRef.current?.abort()
    const controller = new AbortController()
    pollingAbortRef.current = controller

    prevUploadJobStatusRef.current = uploadJobStatus
    setUploadJobStatus('uploading')

    try {
      const newDocumentIds = await documentConversationService.processDocumentFiles(
        conversation.id,
        entries.map((entry) => entry.file),
        (status, _jobId) => {
          setUploadJobStatus(status)
        },
        queryClient,
        controller.signal
      )
      // 이번 업로드로 새로 생성된 파일을 미질의 목록에 누적
      unsentDocumentIdsRef.current = [...unsentDocumentIdsRef.current, ...newDocumentIds]

      if (newDocumentIds.length === entries.length) {
        inputRef.current?.attachDocumentIds(
          entries.map((entry, index) => ({
            entryId: entry.id,
            documentId: newDocumentIds[index],
          }))
        )
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        if (error instanceof FileCountExceededError) {
          showErrorToast(ErrorCode.DOCUMENT_FILE_COUNT_EXCEEDED)
          inputRef.current?.clearPendingFiles()
          setUploadJobStatus(prevUploadJobStatusRef.current)
        } else {
          inputRef.current?.markUploadFailed(entries.map((entry) => entry.id))
          setUploadJobStatus('failed')
          showErrorToast(ErrorCode.DOCUMENT_PROCESS_FAILED)

          // TODO failed status 초기화?
        }
      }
    }
  }

  const handleMessageSent = async (query: string, files: File[]) => {
    if (!isReady) return
    const attachedFiles = files?.map((f) => ({
      file_id: uuidv4(),
      name: f.name,
      size: f.size,
      file_type: f.name.split('.').pop() ?? null,
    }))
    autoScrollRef.current?.switchAutoScroll(true)
    requestChatStreaming({ query, files: attachedFiles?.length ? attachedFiles : undefined })
    inputRef.current?.clear()
    // 질의에 포함되어 확정되었으므로 미질의 파일 목록 초기화
    unsentDocumentIdsRef.current = []
    setUploadJobStatus('idle')
    requestAnimationFrame(() => {
      autoScrollRef.current?.scrollToBottomEnd({ behavior: 'smooth' })
    })
  }

  const isEmpty = threads.length === 0

  if (isMessageLoading) {
    return (
      <div className="mx-auto flex h-[calc(100vh)] w-full max-w-full flex-col">
        <header className="flex items-center justify-between border-b border-[#f0f0f0] bg-white px-7 py-3.5">
          <Skeleton className="h-5 w-24" />
          <Skeleton className="size-7 rounded-lg" />
        </header>
        <div className="flex-1 space-y-8 px-7 py-8 sm:py-10">
          <div className="flex justify-end">
            <div className="space-y-2">
              <Skeleton className="h-10 w-[240px] rounded-2xl rounded-tr-none" />
            </div>
          </div>
          <div className="flex justify-start">
            <div className="space-y-2">
              <Skeleton className="h-5 w-14" />
              <Skeleton className="h-24 w-[380px] rounded-2xl rounded-tl-none" />
            </div>
          </div>
          <div className="flex justify-end">
            <div className="space-y-2">
              <Skeleton className="h-10 w-[180px] rounded-2xl rounded-tr-none" />
            </div>
          </div>
          <div className="flex justify-start">
            <div className="space-y-2">
              <Skeleton className="h-5 w-14" />
              <Skeleton className="h-32 w-[420px] rounded-2xl rounded-tl-none" />
            </div>
          </div>
        </div>
        <div className="bg-white px-7 py-4">
          <div className="max-w-reading mx-auto">
            <Skeleton className="h-[52px] w-full rounded-xl" />
          </div>
        </div>
      </div>
    )
  }

  if (!isMessageLoading && isEmpty) {
    return (
      <div className="mx-auto flex h-[calc(100vh)] w-full max-w-full flex-col">
        <div className="flex flex-1 items-center justify-center">
          <ChatErrorMessage
            conversationId={conversation?.id ?? ''}
            errorCode={ErrorCode.CHAT_CONVERSATION_LOADING}
          />
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto flex h-[calc(100vh)] w-full max-w-full flex-col">
      <ChatHeader />
      <AutoScrollProvider
        ref={autoScrollRef}
        enabled={isStreaming}
        onTopReached={onTopReached}
        floatingButtonConfig={{
          scrollBehavior: isStreaming ? 'instant' : 'smooth',
          className: 'bottom-32',
        }}
        className="flex-1"
      >
        {isFetchingNextPage && (
          <div className="flex justify-center py-4">
            <span className="text-faint-foreground text-sm">이전 대화를 불러오는 중...</span>
          </div>
        )}
        <ChatThread surfacedReqId={surfacedButton?.reqId} />
      </AutoScrollProvider>

      <div className="bg-white px-7 py-4">
        <div className="max-w-reading relative mx-auto">
          {isReady &&
            !isStreaming &&
            !isDraining &&
            surfacedButton &&
            surfacedButton.reqId !== dismissedButtonReqId && (
              <div className="absolute inset-x-0 bottom-full z-10 mb-2">
                <PromptButtonOptions
                  block={surfacedButton.block}
                  onSelect={handleButtonOptionSelect}
                  onClose={() => setDismissedButtonReqId(surfacedButton.reqId)}
                />
              </div>
            )}

          {shouldShowPromptInput ? (
            <ChatPromptInput
              ref={inputRef}
              isStreaming={isStreaming}
              conversationId={conversation?.id}
              type={isDocumentMode ? 'fileUploadMode' : 'onlyTextMode'}
              maxFileCount={5}
              placeholder="궁금하신 내용이 있으시면 질문해 주세요."
              disabled={
                !isReady ||
                isStreaming ||
                ['uploading', 'queued', 'processing'].includes(uploadJobStatus)
              }
              fileButtonDisabled={
                isDocumentMode
                  ? ['uploading', 'queued', 'processing'].includes(uploadJobStatus)
                  : false
              }
              stoppable={isStreaming}
              uploadStatus={uploadJobStatus}
              {...(isDocumentMode ? { onFilesChange: handleFilesChange } : {})}
              onSubmit={handleMessageSent}
              onStopButtonClick={() => abortChatStreaming('manual')}
            />
          ) : (
            <ChatAvailabilityNotice
              status={viewStatus}
              isFetching={isFetching}
              onRetry={() => void refetch()}
            />
          )}
        </div>
      </div>
    </div>
  )
}
