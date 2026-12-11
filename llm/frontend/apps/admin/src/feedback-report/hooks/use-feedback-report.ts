import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'

import { feedbackReportService } from '../services'

import type { DislikeReason, LlmQualityType } from '../types'

export function useLlmQualitySummary(month: string, enabled = true) {
  return useQuery({
    queryKey: ['feedback-report', 'llm-quality', 'summary', month],
    queryFn: () => feedbackReportService.getLlmQualitySummary(month),
    enabled,
  })
}

export function useLlmQualityEntries(
  month: string,
  type: LlmQualityType,
  page: number,
  enabled = true
) {
  return useQuery({
    queryKey: ['feedback-report', 'llm-quality', 'entries', month, type, page, 4],
    queryFn: () => feedbackReportService.getLlmQualityEntries(month, type, page, 4),
    enabled,
  })
}

export function useFeedbackSummary(month: string) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['feedback-report', 'summary', month],
    queryFn: () => feedbackReportService.getSummary(month),
  })
  return { data, isLoading, error, refetch }
}

export function useFeedbackEntries(month: string, reason: DislikeReason | null, page: number) {
  return useQuery({
    queryKey: ['feedback-report', 'entries', month, reason, page],
    queryFn: () => feedbackReportService.getEntries(month, reason, page),
    placeholderData: keepPreviousData,
  })
}

export function useExportFeedbackCsv() {
  return useMutation({
    mutationFn: ({ month, reason }: { month: string; reason: DislikeReason | null }) =>
      feedbackReportService.exportCsv(month, reason),
  })
}
