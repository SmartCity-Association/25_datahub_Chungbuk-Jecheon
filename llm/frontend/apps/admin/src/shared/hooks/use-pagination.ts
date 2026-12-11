import { useState, useCallback } from 'react'

import { API_CONFIG } from '@/infrastructure/http/api-config'

export function usePagination(defaultPageSize = API_CONFIG.DEFAULT_PAGE_SIZE) {
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(defaultPageSize)

  const resetPage = useCallback(() => setPage(1), [])

  return {
    page,
    pageSize,
    setPage,
    setPageSize,
    resetPage,
    paginationParams: { page, page_size: pageSize },
  }
}
