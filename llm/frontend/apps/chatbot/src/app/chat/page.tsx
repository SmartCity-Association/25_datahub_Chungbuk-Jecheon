'use client'

import { Suspense, useEffect, useRef, useState } from 'react'

import { useRouter, useSearchParams } from 'next/navigation'

import { useMutation, useQueryClient } from '@tanstack/react-query'

import { ChatAvailabilityNotice } from '@/chat/components/chat-availability-notice'
import { ChatDocumentEmptyState } from '@/chat/components/chat-document-empty-state'
import { EmptyState } from '@/chat/components/chat-empty-state'
import { ChatPromptInput, ChatPromptInputRef } from '@/chat/components/chat-prompt-input'
import { ChatFileUploadStatus } from 'chat-sdk/enums/chat-file-attachment-enum'
import { ChatSessionType } from 'chat-sdk/enums/chat-session-enum'
import { useChatReadinessContext } from 'chat-sdk/providers/chat-readiness-provider'
import { chatService } from 'chat-sdk/services'
import {
  documentConversationService,
  FileCountExceededError,
} from 'chat-sdk/services/document-conversation-service'
import type { ChatFileAttachmentEntry } from 'chat-sdk/types/chat-file-attachment'
import { UploadJobStatus } from 'chat-sdk/types/document'
import { ErrorCode, showErrorToast } from '@/shared/errors'
import { documentSessionState } from '@/shared/lib/document-session-state'
import { fileAttachmentState } from 'chat-sdk/lib/file-attachment-state'
import { navigationState } from '@/shared/lib/navigation-state'

function ChatPageContent() {
  const router = useRouter()
  const queryClient = useQueryClient()
  const inputRef = useRef<ChatPromptInputRef>(null)
  const searchParams = useSearchParams()

  const typeParam = searchParams.get('type')
  const sessionType =
    typeParam === ChatSessionType.Document ? ChatSessionType.Document : ChatSessionType.Conversation
  const isDocument = sessionType === ChatSessionType.Document

  const { isReady, viewStatus, isFetching, refetch } = useChatReadinessContext()

  const [documentSessionId, setDocumentSessionId] = useState<string | null>(null)
  const [uploadJobStatus, setUploadJobStatus] = useState<UploadJobStatus>(ChatFileUploadStatus.Idle)
  const prevUploadJobStatusRef = useRef<UploadJobStatus>(ChatFileUploadStatus.Idle)
  const pollingAbortRef = useRef<AbortController | null>(null)
  const isSubmittingRef = useRef(false)

  // 세션 타입(URL ?type)이 바뀌거나 페이지를 떠날 때 진행 중인 문서 세션을 정리
  useEffect(() => {
    return () => {
      pollingAbortRef.current?.abort()
      pollingAbortRef.current = null

      const currentSessionId = documentSessionState.getDocumentSessionId()
      if (currentSessionId && !isSubmittingRef.current) {
        documentConversationService.abandonDocumentSession(currentSessionId)
      }

      setDocumentSessionId(null)
      setUploadJobStatus(ChatFileUploadStatus.Idle)
      documentSessionState.clear()
      fileAttachmentState.setHasFiles(false)
    }
  }, [sessionType])

  // 탭 닫기/새로고침/주소창 직접 이동: React unmount cleanup이 실행을 보장하지 못하므로
  // pagehide + fetch keepalive 조합으로 별도 처리한다.
  useEffect(() => {
    const handlePageHide = () => {
      const currentSessionId = documentSessionState.getDocumentSessionId()
      if (currentSessionId && !isSubmittingRef.current) {
        documentConversationService.abandonDocumentSessionOnUnload(currentSessionId)
      }
    }

    window.addEventListener('pagehide', handlePageHide)
    return () => window.removeEventListener('pagehide', handlePageHide)
  }, [])

  const { mutate: createConversation, isPending } = useMutation({
    mutationFn: (query: string) =>
      chatService.createConversation({ title: query, session_type: sessionType }),
    onSuccess: (data, query) => {
      isSubmittingRef.current = true
      navigationState.setPendingQuery(query)
      queryClient.invalidateQueries({ queryKey: ['conversations'] })
      router.push(`/chat/${data.id}?type=${sessionType}`)
    },
  })

  const handleSubmit = async (query: string) => {
    if (!isReady || !query.trim() || isPending) return

    if (isDocument && documentSessionId) {
      try {
        await documentConversationService.submitDocumentQuery(documentSessionId, query, queryClient)
      } catch {
        showErrorToast(ErrorCode.CHAT_CONVERSATION_START_FAILED)
        return
      }
      isSubmittingRef.current = true
      navigationState.setPendingQuery(query)
      router.push(`/chat/${documentSessionId}?type=${sessionType}`)
    } else {
      createConversation(query)
    }
  }

  const handleFilesChange = async (entries: ChatFileAttachmentEntry[]) => {
    if (entries.length === 0) {
      pollingAbortRef.current?.abort()
      pollingAbortRef.current = null

      const currentSessionId = documentSessionState.getDocumentSessionId()
      if (currentSessionId) {
        documentConversationService.abandonDocumentSession(currentSessionId)
      }

      setUploadJobStatus(ChatFileUploadStatus.Idle)
      setDocumentSessionId(null)
      documentSessionState.clear()
      fileAttachmentState.setHasFiles(false)
      return
    }

    // 최초 파일 선택 시 conversation 생성
    let sessionId = documentSessionId
    if (!sessionId) {
      try {
        const conv = await chatService.createConversation({
          session_type: ChatSessionType.Document,
        })
        sessionId = conv.id
        setDocumentSessionId(conv.id)
        documentSessionState.setDocumentSessionId(conv.id)
      } catch {
        showErrorToast(ErrorCode.DOCUMENT_SESSION_START_FAILED)
        return
      }
    }

    pollingAbortRef.current?.abort()
    const controller = new AbortController()
    pollingAbortRef.current = controller

    prevUploadJobStatusRef.current = uploadJobStatus
    setUploadJobStatus(ChatFileUploadStatus.Uploading)
    documentSessionState.setActiveJobId(null)
    fileAttachmentState.setHasFiles(true)

    try {
      const newDocumentIds = await documentConversationService.processDocumentFiles(
        sessionId,
        entries.map((entry) => entry.file),
        (status, jobId) => {
          setUploadJobStatus(status)
          documentSessionState.setActiveJobId(jobId ?? null)
        },
        queryClient,
        controller.signal
      )

      // 배치 응답 개수와 요청 개수가 일치할 때만 위치 순서로 documentId를 매칭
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
          setUploadJobStatus(ChatFileUploadStatus.Failed)
          showErrorToast(ErrorCode.DOCUMENT_PROCESS_FAILED)
        }
      }
    }
  }

  // uploading/queued/processing 중에는 파일 버튼 비활성화
  const isFileButtonDisabled = [
    ChatFileUploadStatus.Uploading,
    ChatFileUploadStatus.Queued,
    ChatFileUploadStatus.Processing,
  ].includes(uploadJobStatus)

  // 파일 업로드가 완료되어야 텍스트 입력 및 submit 활성화
  const isInputDisabled =
    (isDocument && uploadJobStatus !== ChatFileUploadStatus.Completed) || isPending

  return (
    <div className="mx-auto flex h-[calc(100vh)] w-full max-w-full flex-col items-center justify-center gap-6 px-7">
      {isDocument ? <ChatDocumentEmptyState /> : <EmptyState onSuggestionClick={handleSubmit} />}
      <div className="max-w-reading w-full">
        {isReady ? (
          <ChatPromptInput
            key={sessionType}
            ref={inputRef}
            isStreaming={false}
            type={isDocument ? 'fileUploadMode' : 'onlyTextMode'}
            maxFileCount={5}
            placeholder="궁금하신 내용이 있으시면 질문해 주세요."
            disabled={isInputDisabled}
            fileButtonDisabled={isDocument ? isFileButtonDisabled : false}
            uploadStatus={uploadJobStatus}
            {...(isDocument ? { onFilesChange: handleFilesChange } : {})}
            onSubmit={(value) => handleSubmit(value)}
            className="border-t-0 pt-0"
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
  )
}

export default function ChatPage() {
  return (
    <Suspense>
      <ChatPageContent />
    </Suspense>
  )
}
