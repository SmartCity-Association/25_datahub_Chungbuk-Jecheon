'use client'

import { useEffect, useRef } from 'react'

import { useQuery } from '@tanstack/react-query'

import {
  CHAT_READINESS_QUERY_KEY,
  getReadinessPollingInterval,
} from 'chat-sdk/constants/readiness-config'
import { chatReadinessService } from 'chat-sdk/services'
import type { ChatReadinessResponse } from 'chat-sdk/types/readiness'

const UNKNOWN_FALLBACK: ChatReadinessResponse = {
  status: 'unknown',
  message: 'readiness status is unknown',
}

export function useChatReadiness() {
  const consecutiveUnknownCountRef = useRef(0)
  const lastProcessedDataUpdatedAtRef = useRef(0)

  const query = useQuery({
    queryKey: CHAT_READINESS_QUERY_KEY,
    queryFn: () => chatReadinessService.getReadiness(),

    retry: false,
    staleTime: 0,

    refetchInterval: (currentQuery) => {
      const data = currentQuery.state.data as ChatReadinessResponse | undefined
      const status = currentQuery.state.error ? 'unknown' : (data?.status ?? 'unknown')
      return getReadinessPollingInterval(status, consecutiveUnknownCountRef.current)
    },

    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
    refetchOnReconnect: true,
  })

  useEffect(() => {
    if (query.dataUpdatedAt === lastProcessedDataUpdatedAtRef.current) return
    lastProcessedDataUpdatedAtRef.current = query.dataUpdatedAt

    if (query.data?.status === 'unknown') {
      consecutiveUnknownCountRef.current += 1
    } else if (query.data) {
      consecutiveUnknownCountRef.current = 0
    }
  }, [query.data, query.dataUpdatedAt])

  useEffect(() => {
    if (query.isError) consecutiveUnknownCountRef.current += 1
  }, [query.errorUpdatedAt, query.isError])

  const normalizedData = query.isError ? UNKNOWN_FALLBACK : query.data

  return {
    ...query,
    data: normalizedData,
    status: normalizedData?.status,
    isReady: normalizedData?.status === 'ready',
    isInitialLoading: query.isPending,
    hasNetworkError: query.isError,
  }
}
