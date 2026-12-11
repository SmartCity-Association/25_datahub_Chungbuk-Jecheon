'use client'

import React, { createContext, useState, useEffect, useMemo } from 'react'

import { useAuth } from '../hooks/use-auth'

export interface OrgScopeState {
  orgCode: string | null
  orgCodes: string[]
  isSingleOrg: boolean
  setOrgCode: (code: string) => void
}

export const OrgScopeContext = createContext<OrgScopeState | undefined>(undefined)

export function OrgScopeProvider({ children }: { children: React.ReactNode }) {
  const { user } = useAuth()
  const orgCodes = user?.organization_codes ?? []
  const isSingleOrg = orgCodes.length === 1

  const [orgCode, setOrgCode] = useState<string | null>(null)

  useEffect(() => {
    if (isSingleOrg && orgCodes[0]) {
      setOrgCode(orgCodes[0])
    }
  }, [isSingleOrg, orgCodes])

  const value = useMemo<OrgScopeState>(
    () => ({
      orgCode,
      orgCodes,
      isSingleOrg,
      setOrgCode,
    }),
    [orgCode, orgCodes, isSingleOrg]
  )

  return <OrgScopeContext.Provider value={value}>{children}</OrgScopeContext.Provider>
}
