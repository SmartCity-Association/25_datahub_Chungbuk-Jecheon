import { useEffect, useRef, useState } from 'react'

/**
 * 목표 문자열을 프레임마다 조금씩 드러내 타자기처럼 보이게 한다.
 *
 * 로컬 모델은 토큰을 거의 동시에(버스트로) 내보내서 스트림만으로는 한 글자씩
 * 렌더되지 않는다. 그래서 도착한 전체 텍스트를 requestAnimationFrame으로 나눠
 * 붙인다. 남은 길이에 비례해 스텝을 키워서, 텍스트가 길어도 지나치게 뒤처지지 않는다.
 *
 * animate가 한 번 true가 되면(스트리밍 시작) 이후 false로 바뀌어도 끝까지 채운다.
 * 히스토리 메시지(animate가 처음부터 false)는 애니메이션 없이 즉시 전체를 보여준다.
 */
export function useTypewriter(target: string, animate: boolean): string {
  const [shown, setShown] = useState(animate ? '' : target)
  const lenRef = useRef(animate ? 0 : target.length)
  const startedRef = useRef(animate)

  useEffect(() => {
    if (animate) startedRef.current = true

    // 애니메이션을 시작한 적이 없으면(히스토리) 항상 전체를 그대로 보여준다.
    if (!startedRef.current) {
      lenRef.current = target.length
      setShown(target)
      return
    }

    // 백스페이스로 줄어드는 경우는 없지만, target이 짧아지면 커서를 맞춘다.
    if (lenRef.current > target.length) {
      lenRef.current = target.length
      setShown(target)
      return
    }

    let raf = 0
    let cancelled = false

    const tick = () => {
      if (cancelled) return
      if (lenRef.current >= target.length) return
      const remaining = target.length - lenRef.current
      // 최소 2자, 남은 양의 1/15씩 붙여 길이에 따라 속도가 자연스럽게 붙는다.
      lenRef.current = Math.min(target.length, lenRef.current + Math.max(2, Math.ceil(remaining / 15)))
      setShown(target.slice(0, lenRef.current))
      raf = requestAnimationFrame(tick)
    }

    raf = requestAnimationFrame(tick)
    return () => {
      cancelled = true
      cancelAnimationFrame(raf)
    }
  }, [animate, target])

  return shown
}
