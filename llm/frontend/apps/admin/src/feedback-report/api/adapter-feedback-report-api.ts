import { apiClient } from '@/infrastructure/http/client'

import {
  FeedbackEntriesSchema,
  FeedbackSummarySchema,
  LlmQualityEntriesSchema,
  LlmQualitySummarySchema,
  type DislikeReason,
  type FeedbackEntries,
  type FeedbackSummary,
  type LlmQualityEntries,
  type LlmQualitySummary,
  type LlmQualityType,
} from '../types'

import type { FeedbackReportApi } from './interface-feedback-report-api'

export class FeedbackReportApiAdapter implements FeedbackReportApi {
  async getLlmQualitySummary(month: string): Promise<LlmQualitySummary> {
    const response = await apiClient.get('/feedback-report/llm-quality/summary', {
      params: { month },
    })
    return LlmQualitySummarySchema.parse(response.data)
  }

  async getLlmQualityEntries(
    month: string,
    type: LlmQualityType,
    page: number,
    size = 4
  ): Promise<LlmQualityEntries> {
    const response = await apiClient.get('/feedback-report/llm-quality/entries', {
      params: { month, type, page, size },
    })
    return LlmQualityEntriesSchema.parse(response.data)
  }

  async getSummary(month: string): Promise<FeedbackSummary> {
    const response = await apiClient.get('/feedback-report/summary', { params: { month } })
    return FeedbackSummarySchema.parse(response.data)
  }

  async getEntries(
    month: string,
    reason: DislikeReason | null,
    page: number
  ): Promise<FeedbackEntries> {
    const params = { month, page, size: 20, ...(reason ? { reason } : {}) }
    const response = await apiClient.get('/feedback-report/entries', {
      params,
    })
    return FeedbackEntriesSchema.parse(response.data)
  }

  async exportCsv(month: string, reason: DislikeReason | null): Promise<void> {
    const params = { month, ...(reason ? { reason } : {}) }
    const response = await apiClient.get('/feedback-report/export', {
      params,
      responseType: 'blob',
    })
    const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8' })
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `feedback-report-${month}.csv`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
  }
}
