'use client'

import React from 'react'

import { AuthProvider } from '@/auth/providers/auth-provider'
import { OrgScopeProvider } from '@/auth/providers/org-scope-provider'
import type { Me } from '@/auth/types'
import { Sidebar } from '@/shared/components/admin/sidebar'

export function ConsoleClientShell({
  children,
  user,
}: {
  children: React.ReactNode
  user: Me
}) {
  return (
    <AuthProvider initialUser={user}>
      <OrgScopeProvider>
        <div className="bg-surface text-ink flex h-screen w-screen">
          <Sidebar />
          <main className="bg-surface-muted flex min-w-0 flex-1 flex-col overflow-hidden">
            {children}
          </main>
        </div>
      </OrgScopeProvider>
    </AuthProvider>
  )
}
