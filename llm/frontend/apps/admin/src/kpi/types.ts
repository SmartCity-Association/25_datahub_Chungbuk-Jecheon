import { z } from 'zod'

export const KpiMetricSchema = z.object({
  code: z.string(),
  name: z.string(),
  value: z.number().int(),
  target_year1: z.number().int().nullable().optional(),
  source: z.string(),
  note: z.string().nullable().optional(),
  last_event_at: z.string().nullable().optional(),
})
export type KpiMetric = z.infer<typeof KpiMetricSchema>

export const KpiOverviewSchema = z.object({ metrics: z.array(KpiMetricSchema) })
export type KpiOverviewResponse = z.infer<typeof KpiOverviewSchema>

export const KpiUserMetricsSchema = z.object({
  unique_users: z.number().int(),
  total_sessions: z.number().int(),
  source: z.string(),
  last_session_at: z.string().nullable().optional(),
  note: z.string().nullable().optional(),
})
export type KpiUserMetrics = z.infer<typeof KpiUserMetricsSchema>

export const TokenUsageSchema = z.object({
  limit_value: z.number().int(),
  current_usage: z.number().int(),
  usage_percent: z.number(),
})
export type TokenUsage = z.infer<typeof TokenUsageSchema>

export const KpiCompletedEventMetricsSchema = z.object({
  completed_count: z.number().int(),
  source: z.string(),
  last_completed_at: z.string().nullable().optional(),
  note: z.string().nullable().optional(),
})
export type KpiCompletedEventMetrics = z.infer<typeof KpiCompletedEventMetricsSchema>

export const KpiPublicDataMetricsSchema = z.object({
  integrated_source_types: z.number().int(),
  integrated_documents: z.number().int(),
  source: z.string(),
  last_integrated_at: z.string().nullable().optional(),
  note: z.string().nullable().optional(),
})
export type KpiPublicDataMetrics = z.infer<typeof KpiPublicDataMetricsSchema>

export const KpiEventType = z.enum([
  'settlement_info_answer_completed',
  'settlement_recommendation_explanation_completed',
  'tourism_answer_completed',
  'tourism_recommendation_completed',
])
export type KpiEventType = z.infer<typeof KpiEventType>

export const KpiMetricCode = z.enum([
  'settlement_info_answer_completed',
  'tourism_answer_completed',
])
export type KpiMetricCode = z.infer<typeof KpiMetricCode>
