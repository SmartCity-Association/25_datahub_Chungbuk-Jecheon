'use client'

import { useCallback } from 'react'

import { MicPermissionState } from 'chat-sdk/enums/speech-recognition-enum'

export function useMicPermission() {
  const query = useCallback(async (): Promise<MicPermissionState> => {
    if (typeof navigator === 'undefined' || !navigator.permissions?.query) {
      return MicPermissionState.Unsupported
    }
    try {
      const status = await navigator.permissions.query({
        name: 'microphone' as PermissionName,
      })
      switch (status.state) {
        case 'granted':
          return MicPermissionState.Granted
        case 'denied':
          return MicPermissionState.Denied
        default:
          return MicPermissionState.Prompt
      }
    } catch {
      return MicPermissionState.Unsupported // query 미지원 브라우저
    }
  }, [])

  return { query }
}
