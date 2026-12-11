/** ConversationCreate */
export interface ConversationCreate {
  title?: string | null
  session_type?: string
}

/** ConversationResponse */
export interface ConversationResponse {
  /** @format uuid */
  id: string
  user_id?: string | null
  title?: string | null
  /** @default 0 */
  message_count?: number
  /** @format date-time */
  created_at: string
  /** @format date-time */
  updated_at: string
  session_type?: string
}

/** ConversationListResponse */
export interface ConversationListResponse {
  conversations: ConversationResponse[]
  total: number
  page: number
  size: number
  has_next: boolean
}

/** ConversationUpdate */
export interface ConversationUpdate {
  /** @maxLength 500 */
  title: string
}
