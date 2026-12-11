import { useCallback, useEffect, useRef, useState } from 'react'

export function useTypingQueue(charPerInterval = 1, intervalMs = 20) {
  const queueRef = useRef('')
  const doneRef = useRef(false)
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const [displayedText, setDisplayedText] = useState('')
  const [isDraining, setIsDraining] = useState(false)

  const push = useCallback((text: string) => {
    queueRef.current += text
  }, [])

  const start = useCallback(() => {
    if (timerRef.current) return
    doneRef.current = false
    setIsDraining(true)

    timerRef.current = setInterval(() => {
      if (!queueRef.current) {
        // 큐가 비어있고, 서버 스트리밍도 끝난 경우에만 종료
        if (doneRef.current) {
          clearInterval(timerRef.current!)
          timerRef.current = null
          setIsDraining(false)
        }
        // 아직 스트리밍 중이면 계속 대기
        return
      }
      const chars = queueRef.current.slice(0, charPerInterval)
      queueRef.current = queueRef.current.slice(charPerInterval)
      setDisplayedText((prev) => prev + chars)
    }, intervalMs)
  }, [charPerInterval, intervalMs])

  // 서버 스트리밍 종료 신호 — 큐가 빌 때까지 drain은 계속됨
  const done = useCallback(() => {
    doneRef.current = true
  }, [])

  const reset = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current)
      timerRef.current = null
    }
    queueRef.current = ''
    doneRef.current = false
    setDisplayedText('')
    setIsDraining(false)
  }, [])

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current)
    }
  }, [])

  return { displayedText, isDraining, push, start, done, reset }
}
