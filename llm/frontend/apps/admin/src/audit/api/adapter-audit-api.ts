import { apiClient } from '@/infrastructure/http/client'

import { AuditApi } from './interface-audit-api'
import { AuditLogListSchema, AuditLogListResponse } from '../types'

export class AuditApiAdapter implements AuditApi {
  async getAuditLogs(params?: Record<string, any>): Promise<AuditLogListResponse> {
    const res = await apiClient.get('/audit-logs', { params })
    return AuditLogListSchema.parse(res.data)
  }
}
