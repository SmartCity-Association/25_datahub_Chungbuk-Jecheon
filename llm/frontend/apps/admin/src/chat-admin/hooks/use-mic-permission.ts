'use client'

import { useCallback } from 'react'

import { MicPermissionState } from '@/enums/speech-recognition-enum'

export function useMicPermission() {
  const query = useCallback(async (): Promise<MicPermissionState> => {
    if (typeof navigator === 'undefined' || !navigator.permissions?.query) {
      return MicPermissionState.UNSUPPORTED
    }
    try {
      const status = await navigator.permissions.query({
        name: 'microphone',
      })
      switch (status.state) {
        case 'granted':
          return MicPermissionState.GRANTED
        case 'denied':
          return MicPermissionState.DENIED
        default:
          return MicPermissionState.PROMPT
      }
    } catch {
      return MicPermissionState.UNSUPPORTED // query 미지원 브라우저
    }
  }, [])

  return { query }
}
