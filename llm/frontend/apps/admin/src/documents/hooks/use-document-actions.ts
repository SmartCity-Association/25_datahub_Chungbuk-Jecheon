import { useRef, useState } from 'react'

import { useMutation, useQueryClient } from '@tanstack/react-query'

import { useJobPolling } from '@/shared/hooks/use-job-polling'

import { documentsService } from '../services'
import { DocumentActionType, DocumentActionResponse } from '../types'

type ActionType = DocumentActionType | 'logical_delete'
type ActionCallbacks = {
  onSuccess?: (res: DocumentActionResponse) => void
  onError?: (err: Error) => void
  /** physical_delete 전용: 영구 삭제 사유 (백엔드 필수) */
  reason?: string
}

export function useDocumentAction(actionType: ActionType) {
  const queryClient = useQueryClient()
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const callbacksRef = useRef<ActionCallbacks>({})

  const invalidateDocumentQueries = () => {
    queryClient.invalidateQueries({ queryKey: ['documents'] })
  }

  const { job, isPolling } = useJobPolling(activeJobId, {
    fetchJob: () => documentsService.getJobStatus(activeJobId!),
    invalidateKeys: [['documents']],
    onSuccess: () => {
      setActiveJobId(null)
      invalidateDocumentQueries()
      callbacksRef.current.onSuccess?.({ status: 'completed', action_type: actionType })
    },
    onError: (err: any) => {
      setActiveJobId(null)
      callbacksRef.current.onError?.(err)
    },
  })

  const mutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason?: string }) => {
      switch (actionType) {
        case 'reindex':
          return documentsService.reindexDocument(id)
        case 'restore':
          return documentsService.restoreDocument(id)
        case 'reconcile':
          return documentsService.reconcileDocument(id)
        case 'physical_delete':
          return documentsService.physicalDeleteDocument(id, reason ?? '')
        case 'logical_delete':
        default:
          return documentsService.deleteDocument(id)
      }
    },
    onSuccess: (data, _variables, _context) => {
      if (data.job_id) {
        setActiveJobId(data.job_id)
      } else {
        invalidateDocumentQueries()
        callbacksRef.current.onSuccess?.(data)
      }
    },
    onError: (err) => {
      callbacksRef.current.onError?.(err)
    },
  })

  return {
    mutate: (id: string, opts?: ActionCallbacks) => {
      callbacksRef.current = opts ?? {}
      mutation.mutate({ id, reason: opts?.reason })
    },
    isPending: mutation.isPending || isPolling,
    isPolling,
    job,
    activeJobId,
  }
}
