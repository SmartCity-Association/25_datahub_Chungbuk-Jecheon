import 'server-only'

import { adminServerGet } from '@/infrastructure/http/server'

import { MeSchema, type Me } from './types'

export async function getCurrentUser(): Promise<Me | null> {
  try {
    return MeSchema.parse(await adminServerGet<unknown>('/auth/me'))
  } catch {
    return null
  }
}
