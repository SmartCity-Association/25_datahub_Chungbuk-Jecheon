'use client'

import { ArrowUp, Ban, PaperclipIcon } from 'lucide-react'

import { ACCEPTED_DOCUMENT_TYPES } from 'chat-sdk/enums/file-upload-enum'
import { Spinner } from '@/shared/ui/atom/spinner'
import { cn } from '@/shared/utils/utils'

import { useChatPromptInputContext } from './chat-prompt-input-context'
import { ChatVoiceInput } from './chat-voice-input'

const ICON_BTN_CLASS =
  'w-7 h-7 rounded-lg border-none bg-transparent text-zinc-500 flex items-center justify-center cursor-pointer font-inherit transition-colors hover:bg-zinc-100 disabled:opacity-50 disabled:cursor-not-allowed'

// 파일 첨부 버튼 (좌측): textarea보다 먼저 렌더링되어 좌측에 고정
export const ChatPromptInputFileButton = () => {
  const {
    fileInputRef,
    handleFileChange,
    isUploadingAny,
    isVoiceActive,
    props: { type, maxFileCount, fileButtonDisabled },
  } = useChatPromptInputContext()

  if (type !== 'fileUploadMode') return null

  return (
    <button
      onClick={() => fileInputRef.current?.click()}
      disabled={fileButtonDisabled || isVoiceActive || isUploadingAny}
      type="button"
      className={ICON_BTN_CLASS}
    >
      <PaperclipIcon
        size={16}
        className="text-gray-500 transition-colors duration-300 disabled:text-gray-700/50"
      />
      <input
        ref={fileInputRef}
        multiple={maxFileCount !== 1}
        onChange={handleFileChange}
        type="file"
        className="hidden size-0"
        accept={ACCEPTED_DOCUMENT_TYPES.join(',')}
      />
    </button>
  )
}

// 음성 입력 + 제출/중단 버튼 (우측): textarea(flex-1) 뒤에 렌더링되어 우측 정렬
export const ChatPromptInputSubmitActions = () => {
  const {
    handleSubmit,
    isValueEmpty,
    isUploadingAny,
    setIsVoiceActive,
    setValue,
    props: { disabled, loading, stoppable, onStopButtonClick },
  } = useChatPromptInputContext()

  // 음성 인식 텍스트 주입
  const handleVoiceTranscript = (text: string) => {
    setValue((prev) => (prev ? `${prev} ${text}` : text))
  }

  return (
    <>
      <ChatVoiceInput
        onTranscript={handleVoiceTranscript}
        onActiveChange={setIsVoiceActive}
        disabled={disabled || loading}
      />

      {stoppable ? (
        <button
          className="flex size-9 flex-shrink-0 items-center justify-center rounded-full transition-colors hover:bg-[#7c5cff]/80"
          onClick={onStopButtonClick}
          disabled={isUploadingAny}
        >
          <Ban color="white" size={18} />
        </button>
      ) : (
        <button
          type="submit"
          onClick={handleSubmit}
          disabled={isValueEmpty || disabled || loading || isUploadingAny}
          className={cn(ICON_BTN_CLASS, 'size-9 bg-[#7c5cff] text-white hover:bg-[#6b4de6]')}
        >
          {loading ? <Spinner variant="foreground" className="size-7" /> : <ArrowUp size={14} />}
        </button>
      )}
    </>
  )
}
