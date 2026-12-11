import { ErrorCode, isErrorCode, type ErrorCode as ErrorCodeType } from 'chat-sdk'

export type ErrorMessageDefinition = {
  title?: string
  description: string
  isCritical?: boolean
}

export const ERROR_MESSAGES = {
  [ErrorCode.COMMON_UNKNOWN]: {
    description: '일시적인 시스템 오류가 발생했습니다.\n잠시 후 다시 시도해 주세요.',
  },
  [ErrorCode.COMMON_NETWORK_ERROR]: {
    description: '네트워크 연결을 확인해 주세요.',
  },
  [ErrorCode.COMMON_PERMISSION_DENIED]: {
    description: '접근 권한이 없습니다.',
  },
  [ErrorCode.CHAT_UNKNOWN]: {
    description: '채팅 서비스에 일시적인 오류가 발생했습니다.\n잠시 후 다시 시도해 주세요.',
  },
  [ErrorCode.CHAT_CONVERSATION_START_FAILED]: {
    description: '대화를 시작하지 못했습니다.\n잠시 후 다시 시도해 주세요.',
  },
  [ErrorCode.CHAT_CONVERSATION_LOAD_FAILED]: {
    description: '대화를 불러오지 못했습니다.',
  },
  [ErrorCode.CHAT_DELETE_FAILED]: {
    description: '대화 삭제에 실패했습니다.',
  },
  [ErrorCode.CHAT_RENAME_FAILED]: {
    description: '대화 이름 변경에 실패했습니다.',
  },
  [ErrorCode.CHAT_FEEDBACK_FAILED]: {
    description: '피드백 전송에 실패했습니다.',
  },
  [ErrorCode.CHAT_EXPORT_FAILED]: {
    description: '다운로드에 실패했습니다.\n잠시 후 다시 시도해 주세요.',
  },
  [ErrorCode.CHAT_PROCESS_FAILED]: {
    description:
      '대화 처리 중 오류가 발생하여 답변을 생성하기 어렵습니다.\n잠시 후 다시 시도하시거나 새로운 채팅을 시작해 주세요.',
    isCritical: true,
  },
  [ErrorCode.CHAT_DATA_RETRIEVAL_FAILED]: {
    description:
      '데이터 조회 중 문제가 발생했습니다.\n잠시 후 다시 질문해 주시거나 관리자에게 문의 바랍니다.',
  },
  [ErrorCode.CHAT_MEMORY_EXCEEDED]: {
    description:
      '대화 기억 용량이 초과되었습니다.\n원활한 이용을 위해 새로운 채팅을 다시 시작해 주시기 바랍니다.',
    isCritical: true,
  },
  [ErrorCode.DOCUMENT_UPLOAD_FAILED]: {
    title: '파일 업로드 실패',
    description: '파일 업로드 중 알 수 없는 오류가 발생했습니다.\n다시 시도해 주세요.',
  },
  [ErrorCode.DOCUMENT_INVALID]: {
    title: '유효하지 않은 파일',
    description:
      '파일 내용이 비어 있거나 보안(DRM)이 설정된 문서입니다.\n파일 상태를 확인 후 다시 업로드해 주세요.',
  },
  [ErrorCode.DOCUMENT_DUPLICATE]: {
    title: '중복된 파일',
    description: '이미 등록된 문서입니다.\n중복된 파일은 업로드하실 수 없습니다.',
  },
  [ErrorCode.DOCUMENT_UNKNOWN]: {
    title: '문서 처리 오류',
    description: '문서 처리 중 알 수 없는 오류가 발생했습니다.\n관리자에게 문의 바랍니다.',
  },
  [ErrorCode.DOCUMENT_FILE_COUNT_EXCEEDED]: {
    description: '업로드 가능한 파일 개수를 초과했습니다.',
  },
  [ErrorCode.DOCUMENT_SESSION_START_FAILED]: {
    description: '문서 세션을 시작하지 못했습니다.\n잠시 후 다시 시도해 주세요.',
  },
  [ErrorCode.DOCUMENT_PROCESS_FAILED]: {
    description: '문서 처리에 실패했습니다.\n다시 시도해 주세요.',
  },
  [ErrorCode.DOCUMENT_DOWNLOAD_FAILED]: {
    description: '문서를 다운로드할 수 없습니다.',
  },
  [ErrorCode.DOCUMENT_CONVERSION_FAILED]: {
    title: '문서 변환 실패',
    description: '문서 형식 변환 및 저장에 실패했습니다.\n파일이 손상되지 않았는지 확인해 주세요.',
  },
  [ErrorCode.DOCUMENT_PARSING_FAILED]: {
    title: '문서 파싱 실패',
    description: '문서 파싱 처리에 실패했습니다.\n관리자에게 문의 바랍니다.',
  },
  [ErrorCode.DOCUMENT_CHUNKING_FAILED]: {
    title: '문서 청킹 실패',
    description: '문서 청킹 처리에 실패했습니다.\n파일 내용을 확인해 주세요.',
  },
  [ErrorCode.DOCUMENT_EMBEDDING_FAILED]: {
    title: '문서 임베딩 실패',
    description: '문서 임베딩 처리에 실패했습니다.\n관리자에게 문의 바랍니다.',
  },
  [ErrorCode.DOCUMENT_SAVING_FAILED]: {
    title: '문서 저장 실패',
    description: '문서 저장에 실패했습니다.\n관리자에게 문의 바랍니다.',
  },
  [ErrorCode.CHAT_STREAM_FAILED]: {
    description: '응답이 지연되어 연결이 종료되었습니다.\n새로고침 시 답변이 노출될 수 있습니다.',
  },
  [ErrorCode.CHAT_STREAM_RESUME_FAILED]: {
    description: '대화 연결 복구에 실패했습니다.\n새로고침 시 답변이 노출될 수 있습니다.',
  },
  [ErrorCode.CHAT_STREAM_GONE]: {
    description: '대화 연결이 종료되었습니다.\n새로고침 시 답변이 노출될 수 있습니다.',
  },
  [ErrorCode.CHAT_MODEL_NOT_READY]: {
    description: '현재 채팅 서비스를 준비하고 있습니다.\n잠시 후 다시 시도해 주세요.',
  },
  [ErrorCode.CHAT_SERVER_UNAVAILABLE]: {
    description: '서버가 응답하지 않습니다.\n잠시 후 다시 시도해 주세요.',
  },
  [ErrorCode.CHAT_CONVERSATION_LOADING]: {
    description: '대화를 불러오고 있습니다.',
  },
} satisfies Record<ErrorCodeType, ErrorMessageDefinition>

export function getErrorMessage(code: ErrorCodeType): ErrorMessageDefinition {
  return ERROR_MESSAGES[code]
}

export function getErrorMessageOrFallback(
  code: unknown,
  fallback: ErrorCodeType = ErrorCode.COMMON_UNKNOWN
): ErrorMessageDefinition {
  return isErrorCode(code) ? ERROR_MESSAGES[code] : ERROR_MESSAGES[fallback]
}
