import { useQuery } from '@tanstack/react-query'

import { auditService } from '../services'

export function useAuditLogs(params?: Record<string, any>) {
  return useQuery({
    queryKey: ['audit', 'logs', params],
    queryFn: () => auditService.getAuditLogs(params),
  })
}
