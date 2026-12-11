'use client'

import { useEffect, useState } from 'react'

import { Loader2, Mic, Square } from 'lucide-react'
import { toast } from 'sonner'

import { useMicPermission } from '@/chat-admin/hooks/use-mic-permission'
import { useSpeechRecognition } from '@/chat-admin/hooks/use-speech-recognition'
import { speechRecognitionMessages } from '@/chat-admin/lib/speech-recognition-config'
import { MicPermissionState, SpeechRecognitionStatus } from '@/enums/speech-recognition-enum'

import { ChatMicPermissionDialog, MicPermissionDialogVariant } from './chat-mic-permission-dialog'
import { ChatVoiceIndicator } from './chat-voice-indicator'

type Props = {
  onTranscript: (text: string) => void
  onActiveChange?: (active: boolean) => void
  disabled?: boolean
}

/** 대민 챗봇의 음성 입력(apps/chatbot chat-voice-input.tsx)을 옮긴 것이다. admin은 chat-sdk에 의존하지 않는다. */
export function ChatVoiceInput({ onTranscript, onActiveChange, disabled = false }: Props) {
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
      toast.error(errorMessage)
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
    setDialogVariant('priming') // PROMPT / UNSUPPORTED
  }

  const handleDialogConfirm = () => {
    const variant = dialogVariant
    setDialogVariant(null)
    if (variant === 'priming') start()
  }

  const handleDialogCancel = () => setDialogVariant(null)

  const { statusLabel, unsupported } = speechRecognitionMessages
  const label = !isSupported
    ? unsupported
    : isListening
      ? statusLabel.listening
      : isProcessing
        ? statusLabel.processing
        : statusLabel.idle
  // 듣는 도중 입력이 막혀도 중지할 수 있도록 disabled는 대기 상태에만 적용한다.
  const buttonDisabled = !isSupported || isProcessing || (disabled && !isListening)

  return (
    <>
      <button
        type="button"
        onClick={handleClick}
        disabled={buttonDisabled}
        title={label}
        aria-label={label}
        className={
          isListening
            ? 'bg-danger flex size-[30px] shrink-0 items-center justify-center rounded-lg text-white transition-colors'
            : 'hover:bg-surface-muted text-ink-faint flex size-[30px] shrink-0 items-center justify-center rounded-lg transition-colors disabled:cursor-not-allowed disabled:opacity-40'
        }
      >
        {isProcessing ? (
          <Loader2 className="h-[17px] w-[17px] animate-spin" strokeWidth={1.7} />
        ) : isListening ? (
          <Square className="h-[14px] w-[14px]" strokeWidth={2} />
        ) : (
          <Mic className="h-[17px] w-[17px]" strokeWidth={1.7} />
        )}
      </button>

      {isActive ? <ChatVoiceIndicator label={label} animated={isListening} /> : null}

      <ChatMicPermissionDialog
        open={dialogVariant !== null}
        variant={dialogVariant ?? 'priming'}
        onConfirm={handleDialogConfirm}
        onCancel={handleDialogCancel}
      />
    </>
  )
}
