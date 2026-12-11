import {
  createContext,
  useContext,
  type Dispatch,
  type RefObject,
  type SetStateAction,
} from 'react'

import type { ChatFileAttachmentEntry } from 'chat-sdk/types/chat-file-attachment'

import type { ChatPromptInputProps } from './chat-prompt-input'

export type ChatPromptInputContextValue = {
  value: string
  setValue: Dispatch<SetStateAction<string>>
  entries: ChatFileAttachmentEntry[]
  isUploadingAny: boolean
  isVoiceActive: boolean
  setIsVoiceActive: (active: boolean) => void
  inputDisabled: boolean
  isValueEmpty: boolean
  textareaRef: RefObject<HTMLTextAreaElement>
  fileInputRef: RefObject<HTMLInputElement>
  handleFileChange: (e: React.ChangeEvent<HTMLInputElement>) => void
  handleSubmit: () => void
  removeFile: (entryId: string) => void
  props: ChatPromptInputProps
}

export const ChatPromptInputContext = createContext<ChatPromptInputContextValue | null>(null)

export const useChatPromptInputContext = () => {
  const ctx = useContext(ChatPromptInputContext)
  if (!ctx) {
    throw new Error(
      'ChatPromptInput 서브 컴포넌트는 ChatPromptInput.Root 내부에서만 사용할 수 있습니다.'
    )
  }
  return ctx
}
