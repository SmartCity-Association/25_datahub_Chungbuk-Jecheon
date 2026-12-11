import { useEffect, useRef, useState } from 'react'

import { QueryKey, useQuery, useQueryClient } from '@tanstack/react-query'

import { API_CONFIG } from '@/infrastructure/http/api-config'
import { INGEST_JOB_TERMINAL_STATUSES } from '@/shared/config/ui-config'

export interface JobLike {
  status: string
  progress?: {
    status?: string
    message?: string
    [key: string]: any
  } | null
  [key: string]: any
}

function isTerminalJob(job: JobLike): boolean {
  return (
    INGEST_JOB_TERMINAL_STATUSES.has(job.status as any) ||
    (job.status === 'retry' && job.progress?.status === 'failed')
  )
}

export interface UseJobPollingOptions<T extends JobLike> {
  fetchJob: (id: string) => Promise<T>
  onSuccess?: (job: T) => void
  onError?: (job: T) => void
  invalidateKeys?: QueryKey[]
}

export function useJobPolling<T extends JobLike>(
  jobId: string | null,
  options: UseJobPollingOptions<T>
) {
  const queryClient = useQueryClient()
  const optionsRef = useRef(options)
  const attemptsRef = useRef(0)
  const terminalHandledRef = useRef(false)

  const [job, setJob] = useState<T | undefined>()
  const [isPolling, setIsPolling] = useState(false)

  useEffect(() => {
    optionsRef.current = options
  }, [options])

  useEffect(() => {
    attemptsRef.current = 0
    terminalHandledRef.current = false

    if (!jobId) {
      setJob(undefined)
      setIsPolling(false)
      return
    }

    setIsPolling(true)
  }, [jobId])

  const query = useQuery<T>({
    queryKey: ['document-polling', jobId],

    queryFn: async () => {
      if (!jobId) {
        throw new Error('jobId is required')
      }

      attemptsRef.current += 1

      try {
        return await optionsRef.current.fetchJob(jobId)
      } catch (error) {
        console.error('[useJobPolling] poll error, will retry', error)

        throw error
      }
    },

    enabled: Boolean(jobId) && isPolling,

    refetchInterval: (currentQuery) => {
      const data = currentQuery.state.data

      if (data && isTerminalJob(data)) {
        return false
      }

      if (attemptsRef.current >= API_CONFIG.JOB_POLL_MAX_ATTEMPTS) {
        return false
      }

      return API_CONFIG.JOB_POLL_INTERVAL_MS
    },

    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })

  useEffect(() => {
    if (!jobId || !isPolling) {
      return
    }

    const data = query.data

    if (data) {
      setJob(data)
    }

    if (data && isTerminalJob(data)) {
      if (terminalHandledRef.current) {
        return
      }

      terminalHandledRef.current = true
      setIsPolling(false)

      const currentOptions = optionsRef.current

      if (data.status === 'completed') {
        currentOptions.invalidateKeys?.forEach((key) => {
          queryClient.invalidateQueries({
            queryKey: key,
          })
        })

        currentOptions.onSuccess?.(data)
        return
      }

      if (data.status === 'failed' || data.progress?.status === 'failed') {
        currentOptions.onError?.(data)
      }

      return
    }

    const reachedMaxAttempts = attemptsRef.current >= API_CONFIG.JOB_POLL_MAX_ATTEMPTS

    if (reachedMaxAttempts && query.fetchStatus === 'idle' && !terminalHandledRef.current) {
      terminalHandledRef.current = true
      setIsPolling(false)

      optionsRef.current.onError?.({
        status: 'failed',
      } as T)
    }
  }, [
    jobId,
    isPolling,
    query.data,
    query.dataUpdatedAt,
    query.errorUpdatedAt,
    query.fetchStatus,
    queryClient,
  ])

  return {
    job,
    isPolling,
  }
}
