import React from 'react'

import { redirect } from 'next/navigation'

import { getCurrentUser } from '@/auth/server'
import { ConsoleClientShell } from '@/shared/components/admin/console-client-shell'

export default async function ConsoleLayout({ children }: { children: React.ReactNode }) {
  const user = await getCurrentUser()
  if (!user) redirect('/login')

  return <ConsoleClientShell user={user}>{children}</ConsoleClientShell>
}
