'use client'

import { useQuery } from '@tanstack/react-query'

import { chatPaths } from 'chat-sdk/config/chat-paths'
import { normalizeUrl } from 'chat-sdk/lib/normalize-url'
import type { LinkPreview } from 'chat-sdk/types/link-preview'

async function fetchLinkPreview(url: string): Promise<LinkPreview> {
  const res = await fetch(chatPaths.linkPreview(url))
  if (!res.ok) throw new Error(`link preview failed:${res.status}`)
  return res.json()
}

// queryKey는 정규화 URL로 → /p 와 /p/ 는 동일 캐시(dedup)
export function useLinkPreview(url: string, enabled: boolean) {
  return useQuery({
    queryKey: ['link-preview', normalizeUrl(url)],
    queryFn: () => fetchLinkPreview(url),
    enabled: enabled && !!url,
    staleTime: 1000 * 60 * 60,
    retry: false,
  })
}
