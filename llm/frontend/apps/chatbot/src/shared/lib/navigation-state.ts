let _pendingQuery: string | null = null

export const navigationState = {
  setPendingQuery: (query: string) => {
    _pendingQuery = query
  },
  getPendingQuery: () => _pendingQuery,
  clearPendingQuery: () => {
    _pendingQuery = null
  },
}
