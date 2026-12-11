'use client'

import { useEffect, useState } from 'react'

import { Mic, Square } from 'lucide-react'

import { speechRecognitionMessages } from 'chat-sdk/constants/speech-recognition-config'
import { MicPermissionState, SpeechRecognitionStatus } from 'chat-sdk/enums/speech-recognition-enum'
import { useMicPermission } from 'chat-sdk/hooks/use-mic-permission'
import { useSpeechRecognition } from 'chat-sdk/hooks/use-speech-recognition'
import { showErrorMessageToast } from '@/shared/errors'
import { Spinner } from '@/shared/ui/atom/spinner'
import { cn } from '@/shared/utils/utils'

import { ChatMicPermissionDialog, MicPermissionDialogVariant } from './chat-mic-permission-dialog'

interface ChatVoiceInputProps {
  onTranscript: (text: string) => void
  onActiveChange?: (active: boolean) => void
  disabled?: boolean
  className?: string
}

export function ChatVoiceInput({
  onTranscript,
  onActiveChange,
  disabled = false,
  className,
}: ChatVoiceInputProps) {
  const { status, transcript, isSupported, errorMessage, start, end, reset } =
    useSpeechRecognition()
  const { query } = useMicPermission()
  const [dialogVariant, setDialogVariant] = useState<MicPermissionDialogVariant | null>(null)

  const isListening = status === SpeechRecognitionStatus.LISTENING
  const isProcessing = status === SpeechRecognitionStatus.PROCESSING
  const isActive = isListening || isProcessing

  // 입력 잠금 신호 전달
  useEffect(() => {
    onActiveChange?.(isActive)
  }, [isActive, onActiveChange])

  // 완료 → 텍스트 전달 후 초기화
  useEffect(() => {
    if (status === SpeechRecognitionStatus.COMPLETED && transcript) {
      onTranscript(transcript)
      reset()
    }
  }, [status, transcript, onTranscript, reset])

  // 오류 → toast 후 초기화
  useEffect(() => {
    if (status === SpeechRecognitionStatus.ERROR && errorMessage) {
      showErrorMessageToast(errorMessage)
      reset()
    }
  }, [status, errorMessage, reset])

  const handleClick = async () => {
    if (isListening) {
      end()
      return
    }
    const permission = await query()
    if (permission === MicPermissionState.GRANTED) {
      start()
      return
    }
    if (permission === MicPermissionState.DENIED) {
      setDialogVariant('denied')
      return
    }
    setDialogVariant('priming') // Prompt / Unsupported
  }

  const handleDialogConfirm = () => {
    const variant = dialogVariant
    setDialogVariant(null)
    if (variant === 'priming') start()
  }

  const handleDialogCancel = () => setDialogVariant(null)

  const buttonDisabled = disabled || !isSupported || isProcessing
  const title = isSupported
    ? speechRecognitionMessages.statusLabel.idle
    : speechRecognitionMessages.unsupported

  return (
    <>
      <button
        type="button"
        onClick={handleClick}
        disabled={buttonDisabled}
        title={title}
        aria-label={title}
        className={cn(
          'flex size-9 flex-shrink-0 items-center justify-center rounded-full transition-colors',
          isListening ? 'bg-red-500 text-white' : 'text-zinc-500 hover:bg-zinc-100',
          'disabled:cursor-not-allowed disabled:opacity-50',
          className
        )}
      >
        {isProcessing ? (
          <Spinner variant="foreground" className="size-5" />
        ) : isListening ? (
          <Square size={16} />
        ) : (
          <Mic size={18} className={cn(isListening && 'animate-pulse')} />
        )}
      </button>

      <ChatMicPermissionDialog
        open={dialogVariant !== null}
        variant={dialogVariant ?? 'priming'}
        onConfirm={handleDialogConfirm}
        onCancel={handleDialogCancel}
      />
    </>
  )
}
