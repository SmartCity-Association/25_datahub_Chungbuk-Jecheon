import { useEffect, useState } from 'react';

export function useTimer(time: number, onTimeout?: () => void) {
  const [state, setState] = useState(time);

  useEffect(() => {
    const interval = setInterval(() => {
      setState((prev) => {
        const nextTime = prev - 1000;
        const isTimeout = nextTime <= 0;

        if (isTimeout) {
          clearInterval(interval);

          return 0;
        }

        return nextTime;
      });
    }, 1000);

    return () => {
      clearInterval(interval);
    };
  }, []);

  useEffect(() => {
    if (state <= 0) {
      onTimeout?.();
    }
  }, [state, onTimeout]);

  return state;
}
