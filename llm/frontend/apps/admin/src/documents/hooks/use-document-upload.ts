'use client'

import { useCallback } from 'react'

import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { documentsService } from '../services'
import { useUploadQueue } from '../stores/upload-queue'

/**
 * 업로드 스토어의 파사드.
 *
 * 조각마다 셀렉터를 따로 걸어 구독 범위를 좁힌다. 스토어 전체를 구독하면 진행률이
 * 바뀌는 3초마다 등록 버튼·다이얼로그까지 다시 그려진다.
 */
export function useUploadQueueActions() {
  const openRegisterDialog = useUploadQueue((s) => s.openRegisterDialog)
  const closeRegisterDialog = useUploadQueue((s) => s.closeRegisterDialog)
  const startUpload = useStartUpload()

  return { openRegisterDialog, closeRegisterDialog, startUpload }
}

/** 파일 하나를 업로드하고, 작업이 접수되면 큐에 넣는다. 진행 추적은 useUploadQueueSync 가 맡는다. */
function useStartUpload() {
  const setUploading = useUploadQueue((s) => s.setUploading)
  const closeRegisterDialog = useUploadQueue((s) => s.closeRegisterDialog)
  const enqueue = useUploadQueue((s) => s.enqueue)
  const queryClient = useQueryClient()

  return useCallback(
    (formData: FormData) => {
      const filename = (formData.get('file') as File | null)?.name ?? '파일'

      closeRegisterDialog()
      setUploading(true)

      void documentsService
        .uploadDocument(formData)
        .then((data) => {
          if (data.job_id) {
            enqueue({ jobId: data.job_id, filename })
            return
          }
          // 동기 처리라 추적할 작업이 없다. 목록만 갱신한다.
          queryClient.invalidateQueries({ queryKey: ['documents'] })
        })
        .catch((error: unknown) => {
          const reason = error instanceof Error && error.message ? error.message : '업로드 실패'
          toast.error('업로드 실패', { description: `${filename}: ${reason}` })
        })
        .finally(() => setUploading(false))
    },
    [closeRegisterDialog, setUploading, enqueue, queryClient]
  )
}

/**
 * 기존 호출부 호환용 묶음. 등록 다이얼로그처럼 상태와 동작을 함께 쓰는 곳에서 쓴다.
 * 반환 객체는 매 렌더 새로 만들어지지만, 구독은 위 셀렉터 단위라 리렌더가 번지지 않는다.
 */
export function useDocumentUpload() {
  const registerOpen = useUploadQueue((s) => s.registerOpen)
  const isUploading = useUploadQueue((s) => s.isUploading)
  const { openRegisterDialog, closeRegisterDialog, startUpload } = useUploadQueueActions()

  return { registerOpen, isUploading, openRegisterDialog, closeRegisterDialog, startUpload }
}
