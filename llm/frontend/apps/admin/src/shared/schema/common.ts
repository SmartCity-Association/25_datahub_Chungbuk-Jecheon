import { z } from 'zod'

export const PaginatedSchema = <T extends z.ZodTypeAny>(item: T, key: string) =>
  z.object({
    [key]: z.array(item),
    total: z.number(),
    page: z.number().optional(),
    page_size: z.number().optional(),
  })
