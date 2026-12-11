/* eslint-disable */
/* tslint:disable */
// @ts-nocheck
/*
 * ---------------------------------------------------------------
 * ## THIS FILE WAS GENERATED VIA SWAGGER-TYPESCRIPT-API        ##
 * ##                                                           ##
 * ## AUTHOR: acacode                                           ##
 * ## SOURCE: https://github.com/acacode/swagger-typescript-api ##
 * ---------------------------------------------------------------
 */

/** Role */
export enum Role {
  User = 'user',
  Assistant = 'assistant',
  System = 'system',
}

/** Rating */
export enum Rating {
  Like = 'like',
  Dislike = 'dislike',
}

/** ExportFormat */
export enum ExportFormat {
  Text = 'text',
  Pdf = 'pdf',
}

/** ConversationCreate */
export interface ConversationCreate {
  /** Title */
  title?: string | null
}

/** ConversationListResponse */
export interface ConversationListResponse {
  /** Conversations */
  conversations: ConversationResponse[]
  /** Total */
  total: number
  /** Page */
  page: number
  /** Size */
  size: number
  /** Has Next */
  has_next: boolean
}

/** ConversationResponse */
export interface ConversationResponse {
  /**
   * Id
   * @format uuid
   */
  id: string
  /** User Id */
  user_id?: string | null
  /** Title */
  title?: string | null
  /**
   * Message Count
   * @default 0
   */
  message_count?: number
  /**
   * Created At
   * @format date-time
   */
  created_at: string
  /**
   * Updated At
   * @format date-time
   */
  updated_at: string
}

/** ConversationUpdate */
export interface ConversationUpdate {
  /**
   * Title
   * @maxLength 500
   */
  title: string
}

/** FeedbackCreate */
export interface FeedbackCreate {
  /**
   * Message Id
   * @format uuid
   */
  message_id: string
  rating: Rating
  /** Comment */
  comment?: string | null
}

/** FeedbackListResponse */
export interface FeedbackListResponse {
  /**
   * Conversation Id
   * @format uuid
   */
  conversation_id: string
  /** Feedbacks */
  feedbacks: FeedbackResponse[]
  /** Total */
  total: number
  /** Page */
  page: number
  /** Size */
  size: number
  /** Has Next */
  has_next: boolean
}

/** FeedbackResponse */
export interface FeedbackResponse {
  /**
   * Id
   * @format uuid
   */
  id: string
  /**
   * Message Id
   * @format uuid
   */
  message_id: string
  /** User Id */
  user_id?: string | null
  rating: Rating
  /** Comment */
  comment?: string | null
  /**
   * Created At
   * @format date-time
   */
  created_at: string
}

/** HTTPValidationError */
export interface HTTPValidationError {
  /** Detail */
  detail?: ValidationError[]
}

/** MessageCreate */
export interface MessageCreate {
  /**
   * Content
   * @minLength 1
   * @maxLength 10000
   */
  content: string
  /**
   * Stream
   * SSE 스트리밍 응답 여부
   * @default true
   */
  stream?: boolean
}

/** MessageListResponse */
export interface MessageListResponse {
  /**
   * Conversation Id
   * @format uuid
   */
  conversation_id: string
  /** Messages */
  messages: MessageResponse[]
  /** Total */
  total: number
  /** Page */
  page: number
  /** Size */
  size: number
  /** Has Next */
  has_next: boolean
}

/** MessageMetadata */
export interface MessageMetadata {
  /** Processing Time Ms */
  processing_time_ms?: number | null
  /** Tokens Used */
  tokens_used?: number | null
  /** Model Version */
  model_version?: string | null
  /** Confidence Score */
  confidence_score?: number | null
  /** Error */
  error?: string | null
}

/** MessageResponse */
export interface MessageResponse {
  /**
   * Id
   * @format uuid
   */
  id: string
  /**
   * Session Id
   * @format uuid
   */
  session_id: string
  role: Role
  /** Content */
  content: string
  /**
   * Sources
   * @default []
   */
  sources?: SourceInfo[]
  /**
   * Follow Up Questions
   * @default []
   */
  follow_up_questions?: string[]
  metadata?: MessageMetadata | null
  /** Run Id */
  run_id?: string | null
  /** Status */
  status?: string | null
  /** Error Code */
  error_code?: string | null
  /** Error Stage */
  error_stage?: string | null
  /**
   * Created At
   * @format date-time
   */
  created_at: string
}

/** QueryRequest */
export interface QueryRequest {
  /**
   * Question
   * @minLength 1
   * @maxLength 5000
   */
  question: string
  /** Session Id */
  session_id?: string | null
  /**
   * Top K
   * @min 1
   * @max 20
   * @default 5
   */
  top_k?: number
  /**
   * Stream
   * @default true
   */
  stream?: boolean
  /** Filters */
  filters?: Record<string, any> | null
}

/** SourceInfo */
export interface SourceInfo {
  /**
   * Document Id
   * @default ""
   */
  document_id?: string
  /**
   * Document Title
   * @default ""
   */
  document_title?: string
  /** Page Number */
  page_number?: number | null
  /**
   * Chunk Content
   * @default ""
   */
  chunk_content?: string
  /** Highlighted Content */
  highlighted_content?: string | null
  /**
   * Similarity Score
   * @default 0
   */
  similarity_score?: number
  /** Source Url */
  source_url?: string | null
}

/** TokenResponse */
export interface TokenResponse {
  /** Access Token */
  access_token: string
  /**
   * Token Type
   * @default "bearer"
   */
  token_type?: 'bearer'
  /** User Id */
  user_id: string
  /** Role */
  role: string
  /** Expires In */
  expires_in: number
}

/** ValidationError */
export interface ValidationError {
  /** Location */
  loc: (string | number)[]
  /** Message */
  msg: string
  /** Error Type */
  type: string
  /** Input */
  input?: any
  /** Context */
  ctx?: object
}
