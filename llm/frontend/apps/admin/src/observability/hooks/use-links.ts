import { useQuery } from '@tanstack/react-query'

import { observabilityService } from '../services'

export function useObservabilityLinks() {
  return useQuery({
    queryKey: ['observability', 'links'],
    queryFn: () => observabilityService.getLinks(),
    staleTime: 5 * 60 * 1000, // 5분 캐시
  })
}
