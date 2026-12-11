import { useTimer } from '@/shared/hooks/use-timer'
import { formatTime } from '@/shared/utils/time-util'

export type TimerProps = {
  time: number
  onTimeout?: () => void
  className?: string
}

export const Timer = ({ time, onTimeout, className }: TimerProps) => {
  const timer = useTimer(time, onTimeout)

  return <span className={className}>{timer >= 0 ? formatTime(timer) : ''}</span>
}
