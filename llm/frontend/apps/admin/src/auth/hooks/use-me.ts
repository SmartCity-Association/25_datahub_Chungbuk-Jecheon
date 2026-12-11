import { useQuery } from '@tanstack/react-query'

import { authService } from '../services'

import type { Me } from '../types'

export function useMe(initialData?: Me) {
  return useQuery({
    queryKey: ['auth', 'me'],
    queryFn: () => authService.getMe(),
    initialData,
    retry: false,
    staleTime: Infinity,
    // 요청 없이 머문 화면도 탭으로 돌아올 때 세션을 확인한다. 401이면 apiClient가 /login으로 보낸다.
    refetchOnWindowFocus: 'always',
  })
}
