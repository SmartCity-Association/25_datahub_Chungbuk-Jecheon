'use client'
import { useCallback, useEffect, useReducer, useRef, useState } from 'react'

import {
  speechRecognitionConfig,
  speechRecognitionMessages,
} from 'chat-sdk/constants/speech-recognition-config'
import {
  SpeechRecognitionActionType,
  SpeechRecognitionStatus,
} from 'chat-sdk/enums/speech-recognition-enum'
import {
  SpeechRecognitionAction,
  SpeechRecognitionConstructor,
  SpeechRecognitionErrorEventLike,
  SpeechRecognitionEventLike,
  SpeechRecognitionLike,
  SpeechRecognitionState,
  UseSpeechRecognitionReturn,
} from 'chat-sdk/types/speech-recognition'

const initialState: SpeechRecognitionState = {
  status: SpeechRecognitionStatus.IDLE,
  transcript: '',
  errorMessage: null,
}

const RESTARTABLE = [
  SpeechRecognitionStatus.IDLE,
  SpeechRecognitionStatus.COMPLETED,
  SpeechRecognitionStatus.ERROR,
]

function getRecognitionCtor(): SpeechRecognitionConstructor | null {
  if (typeof window === 'undefined') return null
  return window.SpeechRecognition ?? window.webkitSpeechRecognition ?? null
}

function resolveErrorMessage(code: string): string {
  const { error } = speechRecognitionMessages
  switch (code) {
    case 'not-allowed':
    case 'service-not-allowed':
      return error.notAllowed
    case 'audio-capture':
      return error.audioCapture
    case 'no-speech':
      return error.noSpeech
    case 'network':
      return error.network
    default:
      return error.unknown
  }
}

function reducer(
  state: SpeechRecognitionState,
  action: SpeechRecognitionAction
): SpeechRecognitionState {
  switch (action.type) {
    case SpeechRecognitionActionType.START:
      if (!RESTARTABLE.includes(state.status)) return state
      return { status: SpeechRecognitionStatus.LISTENING, transcript: '', errorMessage: null }

    case SpeechRecognitionActionType.RECOGNITION_STARTED:
      return state

    case SpeechRecognitionActionType.INTERIM_RESULT:
      if (state.status !== SpeechRecognitionStatus.LISTENING) return state
      return { ...state, transcript: action.transcript }

    case SpeechRecognitionActionType.SPEECH_END:
      if (state.status !== SpeechRecognitionStatus.LISTENING) return state
      return { ...state, status: SpeechRecognitionStatus.PROCESSING }

    case SpeechRecognitionActionType.END:
      if (state.status !== SpeechRecognitionStatus.LISTENING) return state
      return initialState

    case SpeechRecognitionActionType.FINAL_RESULT:
      if (state.status !== SpeechRecognitionStatus.PROCESSING) return state
      return {
        ...state,
        status: SpeechRecognitionStatus.COMPLETED,
        transcript: action.transcript,
      }

    case SpeechRecognitionActionType.ERROR:
      return { ...state, status: SpeechRecognitionStatus.ERROR, errorMessage: action.message }

    case SpeechRecognitionActionType.RESET:
      return initialState

    default:
      return state
  }
}

export function useSpeechRecognition(): UseSpeechRecognitionReturn {
  const [state, dispatch] = useReducer(reducer, initialState)
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)
  const finalTranscriptRef = useRef('')
  // 지원 여부는 클라이언트 마운트 후 판정한다.
  // (렌더 중 계산 시 SSR에서 window가 없어 false로 굳어져 버튼이 disabled로 남는 문제 방지)
  const [isSupported, setIsSupported] = useState(false)

  useEffect(() => {
    setIsSupported(getRecognitionCtor() !== null)
  }, [])

  const start = useCallback(() => {
    const Ctor = getRecognitionCtor()
    if (!Ctor) return

    const recognition = new Ctor()
    recognition.lang = speechRecognitionConfig.lang
    recognition.continuous = speechRecognitionConfig.continuous
    recognition.interimResults = speechRecognitionConfig.interimResults
    finalTranscriptRef.current = ''

    recognition.onstart = () => dispatch({ type: SpeechRecognitionActionType.RECOGNITION_STARTED })

    recognition.onresult = (event: SpeechRecognitionEventLike) => {
      let interim = ''
      let final = finalTranscriptRef.current
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i]
        const text = result[0].transcript
        if (result.isFinal) final += text
        else interim += text
      }
      finalTranscriptRef.current = final
      dispatch({
        type: SpeechRecognitionActionType.INTERIM_RESULT,
        transcript: final + interim,
      })
    }

    recognition.onspeechend = () => dispatch({ type: SpeechRecognitionActionType.SPEECH_END })

    recognition.onerror = (event: SpeechRecognitionErrorEventLike) => {
      if (event.error === 'aborted') return
      dispatch({
        type: SpeechRecognitionActionType.ERROR,
        message: resolveErrorMessage(event.error),
      })
    }

    recognition.onend = () => {
      dispatch({
        type: SpeechRecognitionActionType.FINAL_RESULT,
        transcript: finalTranscriptRef.current,
      })
      recognitionRef.current = null
    }

    recognitionRef.current = recognition
    dispatch({ type: SpeechRecognitionActionType.START })
    recognition.start()
  }, [])

  const end = useCallback(() => {
    recognitionRef.current?.abort()
    recognitionRef.current = null
    dispatch({ type: SpeechRecognitionActionType.END })
  }, [])

  const reset = useCallback(() => dispatch({ type: SpeechRecognitionActionType.RESET }), [])

  // 언마운트 시 자원 정리
  useEffect(() => () => recognitionRef.current?.abort(), [])

  return {
    status: state.status,
    transcript: state.transcript,
    isSupported,
    errorMessage: state.errorMessage,
    start,
    end,
    reset,
  }
}
