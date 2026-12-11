import { useQuery } from '@tanstack/react-query'

import { apiClient } from '@/infrastructure/http/client'

export function useHealthCheck() {
  return useQuery({
    queryKey: ['system', 'health-ready'],
    queryFn: async () => {
      const res = await apiClient.get('/health/ready')
      return res.data
    },
    refetchInterval: 30000, // 30초마다 상태 갱신
    retry: 2,
  })
}
