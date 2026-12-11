import type { SourceInfo } from './rag'

/** 메시지 역할 */
export enum Role {
  User = 'user',
  Assistant = 'assistant',
  System = 'system',
}

/** RichResponseFormat */
export enum RichResponseFormat {
  Json = 'json',
  Markdown = 'markdown',
  Text = 'text',
  Button = 'button',
  Card = 'card',
}

/** MessageCreate */
export interface MessageCreate {
  /**
   * Content
   * 사용자 질문 또는 선택한 action 문구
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
  /** 버튼 클릭처럼 FE가 선택한 rich response action. RAG 질문 본문은 content를 사용한다. */
  selected_action?: SelectedAction | null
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
  selected_action?: SelectedAction | null
  langfuse_trace_id?: string | null
  stream_id?: string | null
  message_id?: string | null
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
  rich_response?: RichResponse | null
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
  /**
   * Files
   * @default []
   */
  files?: { file_id: string; name: string; size?: number; file_type?: string }[] | null
}

/** MessageListResponse */
export interface MessageListResponse {
  /** @format uuid */
  conversation_id: string
  messages: MessageResponse[]
  total: number
  page: number
  size: number
  has_next: boolean
}

/** RichResponse */
export interface RichResponse {
  /**
   * FE 렌더 방식
   * @default "text"
   */
  format?: RichResponseFormat
  /**
   * Content
   * format별 실제 렌더 데이터
   */
  content: string | RichResponseBlocksContent
  /**
   * Fallback Text
   * rich renderer 실패 시 표시할 plain text
   * @minLength 1
   */
  fallback_text: string
}

/** RichResponseAction */
export interface RichResponseAction {
  /**
   * Key
   * FE가 서버로 다시 전달할 action 식별자
   * @minLength 1
   * @maxLength 100
   */
  key: string
  /**
   * Text
   * 사용자에게 보여줄 action 문구
   * @minLength 1
   * @maxLength 200
   */
  text: string
}

/** RichResponseBlocksContent */
export interface RichResponseBlocksContent {
  /**
   * Type
   * 구조화 UI block payload
   * @default "blocks"
   */
  type?: 'blocks'
  /**
   * Blocks
   * 렌더링할 block 목록
   * @maxItems 20
   * @minItems 1
   */
  blocks: (
    | ({
        type: 'button'
      } & RichResponseButtonBlock)
    | ({
        type: 'card'
      } & RichResponseCardBlock)
    | ({
        type: 'list'
      } & RichResponseListBlock)
  )[]
}

/** RichResponseButtonBlock */
export interface RichResponseButtonBlock {
  /**
   * Type
   * 버튼 묶음 block
   */
  type: 'button'
  /**
   * Key
   * block 식별자
   * @minLength 1
   * @maxLength 100
   */
  key: string
  /**
   * Text
   * 버튼 위에 표시할 안내 문구
   * @minLength 1
   * @maxLength 1000
   */
  text: string
  /**
   * Actions
   * 버튼 action 목록
   * @maxItems 10
   * @minItems 1
   */
  actions: RichResponseAction[]
}

/** RichResponseCardBlock */
export interface RichResponseCardBlock {
  /**
   * Type
   * 카드 block
   */
  type: 'card'
  /**
   * Key
   * block 식별자
   * @minLength 1
   * @maxLength 100
   */
  key: string
  /**
   * Text
   * 카드 제목
   * @minLength 1
   * @maxLength 2000
   */
  text: string
  /**
   * Description
   * 카드 설명
   */
  description?: string | null
  /**
   * Items
   * 카드 부가 정보
   * @maxItems 20
   */
  items?: RichResponseItem[]
  /**
   * Actions
   * 카드 action 목록
   * @maxItems 10
   */
  actions?: RichResponseAction[]
}

/** RichResponseItem */
export interface RichResponseItem {
  /**
   * Key
   * list/card item 식별자
   * @minLength 1
   * @maxLength 100
   */
  key: string
  /**
   * Text
   * 사용자에게 보여줄 item 문구
   * @minLength 1
   * @maxLength 500
   */
  text: string
}

/** RichResponseListBlock */
export interface RichResponseListBlock {
  /**
   * Type
   * 목록 block
   */
  type: 'list'
  /**
   * Key
   * block 식별자
   * @minLength 1
   * @maxLength 100
   */
  key: string
  /**
   * Text
   * 목록 제목 또는 안내 문구
   * @minLength 1
   * @maxLength 1000
   */
  text: string
  /**
   * Items
   * 목록 item
   * @maxItems 50
   * @minItems 1
   */
  items: RichResponseItem[]
}

/** SelectedAction */
export interface SelectedAction {
  /**
   * Key
   * 사용자가 선택한 action 식별자
   * @minLength 1
   * @maxLength 100
   */
  key: string
  /**
   * Text
   * 사용자가 선택한 action 문구
   * @minLength 1
   * @maxLength 200
   */
  text: string
}
