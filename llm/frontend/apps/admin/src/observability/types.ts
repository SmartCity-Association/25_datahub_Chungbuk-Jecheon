import { z } from 'zod'

export const ExternalLinkSchema = z.object({
  key: z.string(),
  url: z.string().url(),
  label: z.string(),
  category: z.string(),
  open_in: z.string(),
})
export type ExternalLink = z.infer<typeof ExternalLinkSchema>
