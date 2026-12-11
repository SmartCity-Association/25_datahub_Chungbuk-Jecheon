import { useQuery } from '@tanstack/react-query'

import { documentsService } from '../services'

export function useDocumentsList(params?: Record<string, any>) {
  return useQuery({
    queryKey: ['documents', 'list', params],
    queryFn: () => documentsService.listDocuments(params),
  })
}

export function useDocumentDetail(id: string) {
  return useQuery({
    queryKey: ['documents', 'detail', id],
    queryFn: () => documentsService.getDocument(id),
    enabled: !!id,
  })
}

export function useDocumentChunks(id: string, params?: Record<string, any>) {
  return useQuery({
    queryKey: ['documents', 'chunks', id, params],
    queryFn: () => documentsService.getDocumentChunks(id, params),
    enabled: !!id,
  })
}

export function useDocumentVersions(id: string) {
  return useQuery({
    queryKey: ['documents', 'versions', id],
    queryFn: () => documentsService.getDocumentVersions(id),
    enabled: !!id,
  })
}

export function useDocumentStats() {
  return useQuery({
    queryKey: ['documents', 'stats'],
    queryFn: () => documentsService.getStats(),
  })
}
