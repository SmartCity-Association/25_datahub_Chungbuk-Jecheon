import { AuditLogListResponse } from '../types'

export interface AuditApi {
  getAuditLogs(params?: Record<string, any>): Promise<AuditLogListResponse>
}
