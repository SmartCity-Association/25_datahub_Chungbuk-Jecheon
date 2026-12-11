import { useContext } from 'react'

import { AuthActionsContext } from '../providers/auth-provider'

export function useAuthActions() {
  const context = useContext(AuthActionsContext)
  if (!context) {
    throw new Error('useAuthActions must be used within an AuthProvider')
  }
  return context
}
