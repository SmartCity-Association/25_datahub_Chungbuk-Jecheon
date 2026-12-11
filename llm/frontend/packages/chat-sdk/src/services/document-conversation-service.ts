import { QueryClient } from '@tanstack/react-query'

import { chatPaths } from 'chat-sdk/config/chat-paths'
import { chatService } from 'chat-sdk/services'

import type { UploadJobStatus } from '../types/document'

export class FileCountExceededError extends Error {
  constructor(public readonly limit: number) {
    super(`파일은 최대 ${limit}개까지 업로드할 수 있습니다.`)
    this.name = 'FileCountExceededError'
  }
}

export const documentConversationService = {
  async deleteDocumentFile(
    conversationId: string,
    documentId: string,
    queryClient?: QueryClient
  ): Promise<void> {
    const queryKey = ['conversation-files', conversationId]
    let previousSnapshot: unknown

    if (queryClient) {
      // [1] 선행 작업: 쿼리 취소 및 롤백용 원본 스냅샷 메모리 적재
      await queryClient.cancelQueries({ queryKey })
      previousSnapshot = queryClient.getQueryData(queryKey)

      // [2] 낙관적 업데이트: 로컬 캐시 데이터 구조 동기적 조작
      queryClient.setQueryData(queryKey, (oldData: any) => {
        // 타입은 ConversationFileListResponse로 구체화 권장
        if (!oldData) return { files: [], total: 0 }

        const filteredFiles = oldData.files.filter((file: any) => file.document_id !== documentId)

        // 변경된 레퍼런스로 새로운 객체 반환
        return {
          ...oldData,
          files: filteredFiles,
          total: filteredFiles.length,
        }
      })
    }

    try {
      // [3] API 요청 처리 (서버 측 상태 변경)
      await chatService.deleteUploadFiles(conversationId, documentId)

      // 별도의 성공 처리가 불필요함
      // -> API가 성공했다면, 이미 [2]번 단계에서 UI가 변경된 상태를 영구 상태로 확정
    } catch {
      // [4] 에러 발생 시 롤백
      // 서버 데이터 삭제가 실패한 경우에 한정하여 로컬 캐시를 이전 스냅샷으로 강제 복원
      if (queryClient && previousSnapshot) {
        queryClient.setQueryData(queryKey, previousSnapshot)
      }
    }
    // [제거됨] finally 블록의 invalidateQueries를 완전 제거
    // -> 이로 인해 Race Condition 발생 가능성 원천 차단 및 불필요한 네트워크 트래픽 감소
  },

  async processDocumentFiles(
    conversationId: string,
    files: File[],
    onStatusChange: (status: UploadJobStatus, jobId?: string) => void,
    queryClient?: QueryClient,
    _signal?: AbortSignal,
    maxFileCount: number = 5
  ): Promise<string[]> {
    if (!conversationId) {
      alert('conversation ID 없음')
      return []
    }

    try {
      const { files: existingFiles, total: existingCount } =
        await chatService.listConversationFiles(conversationId)

      if (existingCount + files.length > maxFileCount) {
        throw new FileCountExceededError(maxFileCount)
      }

      // 업로드 직전 document_id 스냅샷 (완료 후 차집합으로 신규 파일 식별)
      const existingDocumentIds = new Set(existingFiles.map((file) => file.document_id))

      const { job_id } = await chatService.uploadFiles(conversationId, files, (jobStatus) => {
        if (jobStatus.status === 'processing') {
          onStatusChange('processing', jobStatus.job_id)
        } else if (jobStatus.status === 'queued') {
          onStatusChange('queued', jobStatus.job_id)
        }
      })

      // uploadFiles 내부 폴링이 끝나면 completed로 처리
      onStatusChange('completed', job_id)

      // 완료 후 목록을 재조회하여 이번 업로드로 새로 생성된 document_id만 추출
      const { files: latestFiles } = await chatService.listConversationFiles(conversationId)
      const newDocumentIds = latestFiles
        .map((file) => file.document_id)
        .filter((documentId) => !existingDocumentIds.has(documentId))

      // 완료 후 React Query 캐시 갱신
      queryClient?.invalidateQueries({ queryKey: ['conversation-files', conversationId] })

      return newDocumentIds
    } catch (error) {
      if (error instanceof FileCountExceededError) {
        throw error
      }
      onStatusChange('failed')
      throw error
    }
  },

  async discardUnsentFiles(
    conversationId: string,
    documentIds: string[],
    queryClient?: QueryClient
  ): Promise<void> {
    if (!conversationId || documentIds.length === 0) return

    // 질의 없이 벗어날 때 이번 세션에서 업로드된 파일만 삭제 (best-effort)
    await Promise.all(
      documentIds.map(async (documentId) => {
        try {
          await chatService.deleteUploadFiles(conversationId, documentId)
        } catch {
          // 삭제 실패 시 무시 (서버 배치 클리어에 위임)
        }
      })
    )

    queryClient?.invalidateQueries({ queryKey: ['conversation-files', conversationId] })
  },

  async abandonDocumentSession(conversationId: string): Promise<void> {
    try {
      await chatService.deleteConversation(conversationId)
    } catch {
      // 삭제 실패 시 무시 (배치 클리어에 위임)
    }
  },

  // 탭 닫기/새로고침/주소창 직접 이동 등 페이지가 즉시 파괴되는 상황 전용.
  // axios(XHR) 요청은 이 시점에 완료가 보장되지 않으므로, 브라우저가 페이지 종료 중에도
  // 전송을 이어가주는 fetch keepalive를 사용한다. (sendBeacon은 DELETE를 지원하지 않아 제외)
  abandonDocumentSessionOnUnload(conversationId: string): void {
    try {
      fetch(chatPaths.conversation(conversationId), {
        method: 'DELETE',
        keepalive: true,
      })
    } catch {
      // 언로드 중 발생하는 오류는 무시 (best-effort)
    }
  },

  async submitDocumentQuery(
    conversationId: string,
    query: string,
    queryClient: QueryClient
  ): Promise<void> {
    await chatService.updateConversation(conversationId, { title: query })
    queryClient.invalidateQueries({ queryKey: ['conversations'] })
  },
}
