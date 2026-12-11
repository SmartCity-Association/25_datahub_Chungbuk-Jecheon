import { z } from 'zod'

export const ErrorResponseSchema = z.object({
  error: z.string(),
  detail: z.string().nullable().optional(),
  status_code: z.number().int(),
  error_code: z.string().nullable().optional(),
  error_name: z.string().nullable().optional(),
})

export type ErrorResponse = z.infer<typeof ErrorResponseSchema>
