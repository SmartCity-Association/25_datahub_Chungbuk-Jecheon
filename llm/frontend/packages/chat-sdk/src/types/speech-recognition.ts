import {
  SpeechRecognitionActionType,
  SpeechRecognitionStatus,
} from 'chat-sdk/enums/speech-recognition-enum'

// --- Web Speech API 최소 타입 선언 ---
export interface SpeechRecognitionAlternativeLike {
  readonly transcript: string
  readonly confidence: number
}

export interface SpeechRecognitionResultLike {
  readonly isFinal: boolean
  readonly length: number
  readonly [index: number]: SpeechRecognitionAlternativeLike
}

export interface SpeechRecognitionResultListLike {
  readonly length: number
  readonly [index: number]: SpeechRecognitionResultLike
}

export interface SpeechRecognitionEventLike {
  readonly resultIndex: number
  readonly results: SpeechRecognitionResultListLike
}

export interface SpeechRecognitionErrorEventLike {
  readonly error: string
  readonly message: string
}

export interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  start: () => void
  stop: () => void
  abort: () => void
  onstart: (() => void) | null
  onresult: ((event: SpeechRecognitionEventLike) => void) | null
  onspeechend: (() => void) | null
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null
  onend: (() => void) | null
}

export type SpeechRecognitionConstructor = new () => SpeechRecognitionLike

declare global {
  interface Window {
    SpeechRecognition?: SpeechRecognitionConstructor
    webkitSpeechRecognition?: SpeechRecognitionConstructor
  }
}

// --- reducer state / action ---
export interface SpeechRecognitionState {
  status: SpeechRecognitionStatus
  transcript: string
  errorMessage: string | null
}

export type SpeechRecognitionAction =
  | { type: SpeechRecognitionActionType.START }
  | { type: SpeechRecognitionActionType.RECOGNITION_STARTED }
  | { type: SpeechRecognitionActionType.INTERIM_RESULT; transcript: string }
  | { type: SpeechRecognitionActionType.SPEECH_END }
  | { type: SpeechRecognitionActionType.END }
  | { type: SpeechRecognitionActionType.FINAL_RESULT; transcript: string }
  | { type: SpeechRecognitionActionType.ERROR; message: string }
  | { type: SpeechRecognitionActionType.RESET }

// --- 훅 반환 ---
export interface UseSpeechRecognitionReturn {
  status: SpeechRecognitionStatus
  transcript: string
  isSupported: boolean
  errorMessage: string | null
  start: () => void
  end: () => void
  reset: () => void
}
