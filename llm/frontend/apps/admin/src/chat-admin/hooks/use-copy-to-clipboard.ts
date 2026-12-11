import { useState } from 'react'

import copy from 'copy-to-clipboard'

const COPIED_RESET_MS = 1500

/**
 * 챗봇 `use-copy-to-clipboard`의 동작을 chat-sdk 의존 없이 로컬로 미러한다.
 * 대민 챗봇과 달리 복사 성공 여부를 돌려준다. 실패해도 성공 토스트가 뜨면 안 되기 때문이다.
 */
export function useCopyToClipboard() {
  const [isCopied, setIsCopied] = useState(false)

  const copyToClipboard = async (text: string): Promise<boolean> => {
    const copied = await copy(text)
    if (copied) {
      setIsCopied(true)
      setTimeout(() => setIsCopied(false), COPIED_RESET_MS)
    }
    return copied
  }

  return { isCopied, copy: copyToClipboard }
}
