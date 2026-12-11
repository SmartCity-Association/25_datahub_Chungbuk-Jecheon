import { useContext } from 'react'

import { OrgScopeContext } from '../providers/org-scope-provider'

export function useOrgScope() {
  const context = useContext(OrgScopeContext)
  if (!context) {
    throw new Error('useOrgScope must be used within an OrgScopeProvider')
  }
  return context
}
