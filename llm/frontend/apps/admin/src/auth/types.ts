import { z } from 'zod'

export const AdminRole = z.enum(['super_admin', 'owner', 'admin', 'member', 'viewer'])
export type AdminRole = z.infer<typeof AdminRole>

export const UserType = z.enum(['internal_staff', 'public_official'])
export type UserType = z.infer<typeof UserType>

export const MeSchema = z.object({
  user_id: z.string(),
  username: z.string().nullable().optional(),
  roles: z.array(z.string()),
  role: AdminRole,
  external_idp: z.string().nullable().optional(),
  external_subject: z.string().nullable().optional(),
  user_type: z.string().nullable().optional(),
  organization_codes: z.array(z.string()).default([]),
  is_superadmin: z.boolean().default(false),
})
export type Me = z.infer<typeof MeSchema>

export const LogoutSchema = z.object({
  logout_url: z.string().nullable().optional(),
})
export type LogoutResponse = z.infer<typeof LogoutSchema>

export const AdminChatTokenResponseSchema = z.object({
  access_token: z.string().min(1),
  token_type: z.literal('bearer'),
  expires_in: z.number().int().positive(),
  admin_id: z.string().regex(/^[A-Za-z0-9_]+$/),
  is_admin: z.literal(true),
})

export type AdminChatTokenResponse = z.infer<typeof AdminChatTokenResponseSchema>

export type AdminChatToken = Omit<AdminChatTokenResponse, 'access_token'> & {
  access_token: string
}

export const splitAdminChatToken = (response: AdminChatTokenResponse): AdminChatToken => {
  const separatorIndex = response.access_token.indexOf('-')
  if (separatorIndex <= 0 || separatorIndex === response.access_token.length - 1) {
    throw new Error('Invalid admin chat token')
  }
  const prefix = response.access_token.slice(0, separatorIndex)
  if (prefix !== response.admin_id) {
    throw new Error('admin_id does not match token prefix')
  }
  return {
    ...response,
    access_token: response.access_token.slice(separatorIndex + 1),
  }
}
