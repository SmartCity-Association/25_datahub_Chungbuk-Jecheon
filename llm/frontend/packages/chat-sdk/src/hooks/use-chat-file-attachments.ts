import { useMemo, useReducer, type Reducer } from 'react'

import { produce } from 'immer'
import { v4 as uuidv4 } from 'uuid'

import { ChatFileAttachmentActionType } from 'chat-sdk/enums/chat-file-attachment-enum'
import type {
  ChatFileAttachmentAction,
  ChatFileAttachmentEntry,
  ChatFileAttachmentState,
} from 'chat-sdk/types/chat-file-attachment'
import {
  MAX_FILES_PER_REQUEST,
  MAX_SINGLE_FILE_SIZE,
  MAX_TOTAL_FILE_SIZE,
} from 'chat-sdk/enums/file-upload-enum'

const initialState: ChatFileAttachmentState = { entries: [] }

export type ChatFileAttachmentValidationResult =
  | { valid: true }
  | { valid: false; reason: 'file_size' | 'file_count' | 'total_size'; message: string }

const bytesToMegabytes = (bytes: number) => bytes / 1024 / 1024

/**
 * 브라우저에서 백엔드 업로드 제한을 미리 검증한다.
 * 제한값과 정확히 같은 크기/개수는 허용하고, 초과한 경우에만 거부한다.
 */
export const validateChatFileAttachments = (
  files: File[],
  existingEntries: ChatFileAttachmentEntry[] = [],
  maxFileCount = MAX_FILES_PER_REQUEST
): ChatFileAttachmentValidationResult => {
  const oversizedFile = files.find((file) => file.size > MAX_SINGLE_FILE_SIZE)
  if (oversizedFile) {
    return {
      valid: false,
      reason: 'file_size',
      message: `파일 1개당 최대 ${bytesToMegabytes(MAX_SINGLE_FILE_SIZE)}MB까지 업로드할 수 있습니다. (${oversizedFile.name})`,
    }
  }

  if (existingEntries.length + files.length > maxFileCount) {
    return {
      valid: false,
      reason: 'file_count',
      message: `파일은 최대 ${maxFileCount}개까지 업로드할 수 있습니다.`,
    }
  }

  const existingSize = existingEntries.reduce((total, entry) => total + entry.file.size, 0)
  const selectedSize = files.reduce((total, file) => total + file.size, 0)
  if (existingSize + selectedSize > MAX_TOTAL_FILE_SIZE) {
    return {
      valid: false,
      reason: 'total_size',
      message: `세션당 파일은 최대 ${bytesToMegabytes(MAX_TOTAL_FILE_SIZE)}MB까지 업로드할 수 있습니다.`,
    }
  }

  return { valid: true }
}

// 파일 선택/드롭 즉시 업로드 요청이 시작되는 현재 서비스 흐름과 맞춰
// pending 단계를 별도로 두지 않고 uploading으로 바로 진입시킴
export const createChatFileAttachmentEntries = (files: File[]): ChatFileAttachmentEntry[] =>
  files.map((file) => ({
    id: uuidv4(),
    file,
    status: 'uploading',
  }))

const chatFileAttachmentReducer: Reducer<ChatFileAttachmentState, ChatFileAttachmentAction> = (
  state,
  action
) =>
  produce(state, (draft) => {
    switch (action.type) {
      case ChatFileAttachmentActionType.FilesAdded:
        draft.entries.push(...action.entries)
        return

      case ChatFileAttachmentActionType.FileUploaded: {
        const entry = draft.entries.find((e) => e.id === action.entryId)
        if (entry) {
          entry.documentId = action.documentId
          entry.status = 'uploaded'
        }
        return
      }

      case ChatFileAttachmentActionType.FileUploadedFailed:
        // 결정 사항: 업로드 실패 시 사용자 개입 없이 자동 제거
        draft.entries = draft.entries.filter((e) => e.id !== action.entryId)
        return

      case ChatFileAttachmentActionType.FileRemoved:
        draft.entries = draft.entries.filter((e) => e.id !== action.entryId)
        return

      case ChatFileAttachmentActionType.Reset:
        draft.entries = []
        return

      default:
        return
    }
  })

export const useChatFileAttachments = () => {
  const [state, dispatch] = useReducer(chatFileAttachmentReducer, initialState)

  // 결정 사항: uploading 상태가 하나라도 있으면 전체 잠금
  const isUploadingAny = useMemo(
    () => state.entries.some((entry) => entry.status === 'uploading'),
    [state.entries]
  )

  return {
    entries: state.entries,
    isUploadingAny,
    dispatch,
  }
}
