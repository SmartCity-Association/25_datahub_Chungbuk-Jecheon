import { QueryClient } from '@tanstack/react-query'
import { isAxiosError } from 'axios'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60 * 60 * 2,
      gcTime: 1000 * 60 * 60 * 2,
      retry: (failureCount, error) => {
        if (isAxiosError(error) && (error.response?.status ?? 0) < 500) return false
        return failureCount < 2
      },
    },
  },
})
