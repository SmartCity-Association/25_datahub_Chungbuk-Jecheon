import { z } from 'zod'

export const DislikeReasonSchema = z.enum([
  'incorrect_or_incomplete',
  'irrelevant_sources',
  'missing_information',
  'style_or_tone',
  'other',
])
export type DislikeReason = z.infer<typeof DislikeReasonSchema>

export const FeedbackReasonBreakdownSchema = z.object({
  reason: DislikeReasonSchema,
  label: z.string(),
  count: z.number().int().nonnegative(),
  percent: z.number().nonnegative(),
})

export const FeedbackSummarySchema = z.object({
  month: z.string(),
  total_feedbacks: z.number().int().nonnegative(),
  total_dislikes: z.number().int().nonnegative(),
  total_likes: z.number().int().nonnegative(),
  dislike_ratio: z.number().nonnegative(),
  previous_month_dislikes: z.number().int().nonnegative(),
  previous_month_delta: z.number().nullable(),
  previous_month_comparable: z.boolean(),
  breakdown: z.array(FeedbackReasonBreakdownSchema),
})
export type FeedbackSummary = z.infer<typeof FeedbackSummarySchema>

export const FeedbackEntrySchema = z.object({
  id: z.string().uuid(),
  message_id: z.string().uuid(),
  session_id: z.string().uuid(),
  user_id: z.string().uuid().nullable(),
  rating: z.literal('dislike'),
  dislike_reasons: z.array(DislikeReasonSchema),
  comment: z.string().nullable(),
  prompt_versions: z.record(z.string(), z.union([z.number(), z.string()])).default({}),
  created_at: z.string(),
})
export type FeedbackEntry = z.infer<typeof FeedbackEntrySchema>

export const FeedbackEntriesSchema = z.object({
  items: z.array(FeedbackEntrySchema),
  total: z.number().int().nonnegative(),
  page: z.number().int().positive(),
  size: z.number().int().positive(),
  has_next: z.boolean(),
})
export type FeedbackEntries = z.infer<typeof FeedbackEntriesSchema>

export const REASON_LABELS: Record<DislikeReason, string> = {
  incorrect_or_incomplete: '올바르지 않거나 끝까지 작성되지 않음',
  irrelevant_sources: '관련 없는 자료를 사용했음',
  missing_information: '필요한 정보를 찾지 못했음',
  style_or_tone: '스타일 또는 어조',
  other: '기타',
}

export const LlmQualityTypeSchema = z.enum(['answer_failure', 'ungrounded'])
export type LlmQualityType = z.infer<typeof LlmQualityTypeSchema>

const QualityCardSchema = z.object({
  count: z.number().int().nonnegative(),
  rate: z.number().nonnegative(),
  denominator: z.number().int().nonnegative(),
  previous_count: z.number().int().nonnegative(),
  delta_count: z.number().int(),
})

export const QualityRecommendationSchema = z.object({
  code: z.string(),
  title: z.string(),
  description: z.string(),
  actions: z.array(z.string()),
})

export const LlmQualitySummarySchema = z.object({
  month: z.string(),
  timezone: z.literal('Asia/Seoul'),
  population: z.object({
    eligible_terminal_answers: z.number().int().nonnegative(),
    groundedness_evaluated_answers: z.number().int().nonnegative(),
    blocked_answers: z.number().int().nonnegative(),
    legacy_excluded_answers: z.number().int().nonnegative(),
    judge_coverage: z.number().nonnegative(),
  }),
  answer_failure: QualityCardSchema,
  ungrounded: QualityCardSchema.extend({
    threshold: z.number().nullable(),
    threshold_mixed: z.boolean(),
  }),
  recommendations: z.record(LlmQualityTypeSchema, QualityRecommendationSchema.nullable()),
  data_quality: z.object({
    metadata_inconsistent_count: z.number().int().nonnegative(),
    missing_request_link_count: z.number().int().nonnegative(),
  }),
})
export type LlmQualitySummary = z.infer<typeof LlmQualitySummarySchema>

export const LlmQualityEntriesSchema = z.object({
  type: LlmQualityTypeSchema,
  items: z.array(
    z.object({
      id: z.string().uuid(),
      question_excerpt: z.string(),
      final_score: z.number().nullable(),
      occurred_at: z.string(),
    })
  ),
  total: z.number().int().nonnegative(),
  page: z.number().int().positive(),
  size: z.number().int().positive().max(20),
  has_next: z.boolean(),
  recommendation: QualityRecommendationSchema.nullable(),
})
export type LlmQualityEntries = z.infer<typeof LlmQualityEntriesSchema>
