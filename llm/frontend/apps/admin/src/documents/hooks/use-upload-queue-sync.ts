'use client'

import { useEffect } from 'react'

import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import { resolveJobOutcome } from '../lib/upload-job-outcome'
import { documentsService } from '../services'
import { useUploadQueue } from '../stores/upload-queue'

/** 워커 진행률 폴링 간격. admin-api 의 job 조회는 가볍고 멱등이라 3초로 둔다. */
const POLL_INTERVAL_MS = 3000

/**
 * 업로드 큐를 서버와 맞추는 루프.
 *
 * 마운트 시 저장된 항목을 한 번 대조하고, 그 뒤 진행 중 항목만 주기적으로 조회한다.
 * 종료 순간을 실시간으로 잡을 필요가 없다는 게 이 설계의 전제다 — 다른 화면에 가 있는
 * 동안 작업이 끝나도, 돌아와서 대조하면 결론이 나온다.
 *
 * `useJobPolling` 을 쓰지 않는 이유는 둘이다. 단일 job 전용이라 배열을 돌 수 없고,
 * 5분(JOB_POLL_MAX_ATTEMPTS×3초) 상한에 걸리면 스스로 실패를 만들어 낸다. 큰 PDF 는
 * 5분을 넘기는데 그걸 실패로 보면 멀쩡한 작업이 실패로 뜬다.
 */
export function useUploadQueueSync() {
  const uploads = useUploadQueue((s) => s.uploads)
  const patch = useUploadQueue((s) => s.patch)
  const remove = useUploadQueue((s) => s.remove)
  const queryClient = useQueryClient()

  // 스토어가 skipHydration 이라 복원을 여기서 건다. 첫 렌더는 서버와 같은 빈 배열이어야 한다.
  useEffect(() => {
    void useUploadQueue.persist.rehydrate()
  }, [])

  // 배열 참조가 아니라 진행 중 job_id 목록으로 비교한다. 진행률만 바뀌었다고
  // 인터벌을 다시 걸면 3초 주기가 매번 리셋된다.
  const pendingKey = uploads
    .filter((item) => item.state === 'processing')
    .map((item) => item.jobId)
    .join(',')

  useEffect(() => {
    if (!pendingKey) return

    let cancelled = false

    const tick = async () => {
      const jobIds = pendingKey.split(',')
      for (const jobId of jobIds) {
        if (cancelled) return

        const item = useUploadQueue.getState().uploads.find((entry) => entry.jobId === jobId)
        if (!item) continue

        let outcome
        try {
          outcome = resolveJobOutcome(await documentsService.getJobStatus(jobId), item.startedAt)
        } catch {
          // 일시적인 네트워크 실패로 큐를 건드리지 않는다. 다음 주기에 다시 묻는다.
          continue
        }
        if (cancelled) return

        switch (outcome.kind) {
          case 'done':
            remove(jobId)
            queryClient.invalidateQueries({ queryKey: ['documents'] })
            break
          case 'failed':
            patch(jobId, { state: 'failed', error: outcome.error })
            toast.error(`${item.filename}: ${outcome.error}`)
            break
          case 'ghost':
            // 7일이 지나 결론을 낼 수 없는 항목이다. 조용히 버린다.
            remove(jobId)
            break
          case 'processing':
            patch(jobId, { progress: outcome.progress, message: outcome.message })
            break
        }
      }
    }

    void tick()
    const timer = setInterval(() => void tick(), POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [pendingKey, patch, remove, queryClient])
}
