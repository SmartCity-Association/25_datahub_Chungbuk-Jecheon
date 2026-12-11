import { z } from 'zod'

export const DatasourceType = z.enum([
  'public_api',
  'public_file',
  'administrative_data',
  'document',
  'local',
])
export type DatasourceType = z.infer<typeof DatasourceType>

export const DatasourceStatus = z.enum([
  'active',
  'inactive',
  'syncing',
])
export type DatasourceStatus = z.infer<typeof DatasourceStatus>

export const DatasourceRunStatus = z.enum([
  'queued',
  'completed',
  'failed',
])
export type DatasourceRunStatus = z.infer<typeof DatasourceRunStatus>
