import { z } from 'zod'

export const AuditLogSchema = z.object({
  id: z.string(),
  actor_user_id: z.string().nullable().optional(),
  actor_role: z.string().nullable().optional(),
  action: z.string(),
  resource_type: z.string(),
  resource_id: z.string().nullable().optional(),
  ip_address: z.string().nullable().optional(),
  user_agent: z.string().nullable().optional(),
  metadata: z.record(z.string(), z.unknown()).default({}),
  created_at: z.string(),
})
export type AuditLog = z.infer<typeof AuditLogSchema>

export const AuditLogListSchema = z.object({
  logs: z.array(AuditLogSchema),
  total: z.number(),
  page: z.number().optional(),
  page_size: z.number().optional(),
})
export type AuditLogListResponse = z.infer<typeof AuditLogListSchema>
