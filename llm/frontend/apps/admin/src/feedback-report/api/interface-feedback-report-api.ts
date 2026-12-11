import type {
  DislikeReason,
  FeedbackEntries,
  FeedbackSummary,
  LlmQualityEntries,
  LlmQualitySummary,
  LlmQualityType,
} from '../types'

export interface FeedbackReportApi {
  getSummary(month: string): Promise<FeedbackSummary>
  getEntries(month: string, reason: DislikeReason | null, page: number): Promise<FeedbackEntries>
  exportCsv(month: string, reason: DislikeReason | null): Promise<void>
  getLlmQualitySummary(month: string): Promise<LlmQualitySummary>
  getLlmQualityEntries(
    month: string,
    type: LlmQualityType,
    page: number,
    size?: number
  ): Promise<LlmQualityEntries>
}
