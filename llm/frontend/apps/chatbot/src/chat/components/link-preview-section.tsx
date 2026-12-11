'use client'

import { useMemo } from 'react'

import { LinkPreviewCard } from '@/chat/components/link-preview-card'
import { extractLinks } from 'chat-sdk/lib/extract-links'

type LinkPreviewSectionProps = {
  markdown: string
  isStreaming?: boolean
}

export function LinkPreviewSection({ markdown, isStreaming = false }: LinkPreviewSectionProps) {
  // 스트리밍 중에는 파싱하지 않음. 종료 후에만 추출.

  const urls = useMemo(() => (isStreaming ? [] : extractLinks(markdown)), [markdown, isStreaming])

  if (isStreaming || urls.length === 0) return null

  return (
    <div className="-mb-1 flex snap-x snap-mandatory gap-2 overflow-x-auto pb-1">
      {urls.map((url) => (
        <div key={url} className="h-28 w-80 shrink-0 snap-start">
          <LinkPreviewCard href={url}>{url}</LinkPreviewCard>
        </div>
      ))}
    </div>
  )
}
