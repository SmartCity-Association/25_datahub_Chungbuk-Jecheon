import { useRef, useState } from 'react'

import { useMutation, useQueryClient } from '@tanstack/react-query'

import { useJobPolling } from '@/shared/hooks/use-job-polling'

import { documentsService } from '../services'

type UploadCallbacks = {
  onSuccess?: () => void
  onError?: (err: unknown) => void
}

/**
 * 단건 업로드 + 폴링 훅.
 *
 * 화면(문서 등록 다이얼로그)은 이 훅이 아니라 `DocumentUploadProvider`를 쓴다 —
 * 다중 업로드 순차 큐가 그쪽에 있다. 현재 이 훅의 사용처는 테스트뿐이므로,
 * 다중 업로드로 통합하거나 제거할지는 별도로 정한다.
 */
export function useUploadDocument() {
  const queryClient = useQueryClient()
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const callbacksRef = useRef<UploadCallbacks>({})

  const invalidateDocumentQueries = () => {
    queryClient.invalidateQueries({ queryKey: ['documents'] })
  }

  const { isPolling } = useJobPolling(activeJobId, {
    fetchJob: () => documentsService.getJobStatus(activeJobId!),
    invalidateKeys: [['documents']],
    onSuccess: () => {
      setActiveJobId(null)
      invalidateDocumentQueries()
      callbacksRef.current.onSuccess?.()
    },
    onError: (err: unknown) => {
      setActiveJobId(null)
      callbacksRef.current.onError?.(err)
    },
  })

  const mutation = useMutation({
    mutationFn: (formData: FormData) => documentsService.uploadDocument(formData),
    onSuccess: (data) => {
      if (data.job_id) {
        setActiveJobId(data.job_id)
      } else {
        invalidateDocumentQueries()
        callbacksRef.current.onSuccess?.()
      }
    },
    onError: (err) => {
      callbacksRef.current.onError?.(err)
    },
  })

  return {
    mutate: (formData: FormData, opts?: UploadCallbacks) => {
      callbacksRef.current = opts ?? {}
      mutation.mutate(formData)
    },
    isPending: mutation.isPending || isPolling,
    isPolling,
  }
}
