/** 피드백 평점 */
export enum Rating {
  Like = 'like',
  Dislike = 'dislike',
}

/** 부정 피드백 사유 */
export enum DislikeReason {
  IncorrectOrIncomplete = 'incorrect_or_incomplete',
  IrrelevantSources = 'irrelevant_sources',
  MissingInformation = 'missing_information',
  StyleOrTone = 'style_or_tone',
  Other = 'other',
}

/** FeedbackCreate */
export interface FeedbackCreate {
  /** @format uuid */
  message_id: string
  rating: Rating
  comment?: string | null
  dislike_reasons?: DislikeReason[] | null
}

/** FeedbackResponse */
export interface FeedbackResponse {
  /** @format uuid */
  id: string
  /** @format uuid */
  message_id: string
  user_id?: string | null
  rating: Rating
  comment?: string | null
  dislike_reasons?: DislikeReason[] | null
  /** @format date-time */
  created_at: string
}

/** FeedbackListResponse */
export interface FeedbackListResponse {
  /** @format uuid */
  conversation_id: string
  feedbacks: FeedbackResponse[]
  total: number
  page: number
  size: number
  has_next: boolean
}
