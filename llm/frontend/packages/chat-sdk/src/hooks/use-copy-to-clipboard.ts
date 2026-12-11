'use client'

import { useState, useRef } from 'react'
import copy from 'copy-to-clipboard'
export function useCopyToClipboard() {
  const [isCopied, setIsCopied] = useState(false)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const copyToClipboard = (text: string) => {
    if (isCopied) return

    copy(text)
    setIsCopied(true)

    timerRef.current = setTimeout(() => {
      setIsCopied(false)
    }, 1500)
  }

  return { isCopied, copy: copyToClipboard }
}
