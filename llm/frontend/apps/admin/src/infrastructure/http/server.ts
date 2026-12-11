import 'server-only'

import { cookies } from 'next/headers'

function getAdminApiBaseUrl(): string {
  const url =
    process.env.ADMIN_API_INTERNAL_URL ??
    process.env.ADMIN_API_DEV_URL ??
    process.env.NEXT_PUBLIC_API_BASE_URL

  if (!url || url.startsWith('/')) {
    throw new Error('ADMIN_API_INTERNAL_URL is required for server-side admin requests')
  }
  return url.replace(/\/+$/, '')
}

export async function adminServerGet<T>(path: string): Promise<T> {
  const cookieHeader = cookies().toString()
  const response = await fetch(`${getAdminApiBaseUrl()}${path}`, {
    headers: cookieHeader ? { cookie: cookieHeader } : undefined,
    cache: 'no-store',
  })

  if (!response.ok) {
    throw new Error(`Admin API request failed: ${response.status}`)
  }
  return response.json() as Promise<T>
}
