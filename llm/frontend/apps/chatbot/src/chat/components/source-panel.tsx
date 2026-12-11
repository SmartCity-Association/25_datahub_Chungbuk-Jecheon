'use client'

import { FileText } from 'lucide-react'

import type { Footnote } from 'chat-sdk/lib/build-footnotes'
import type { GroupedSource } from 'chat-sdk/types/chat'
import type { SourceInfo } from 'chat-sdk/types/rag'
import { ErrorCode, showErrorToast } from '@/shared/errors'

import { chatService } from 'chat-sdk/services'

interface SourcePanelProps {
  sources: SourceInfo[]
  footnotes?: Footnote[]
}

// 문서 조인 키: groupByDocument와 footnote 양쪽에서 동일하게 사용해야
// 매칭이 깨지지 않는다(document_id 없으면 title로 대체).
function documentKey(s: Pick<SourceInfo, 'document_id' | 'document_title'>): string {
  return s.document_id ?? s.document_title ?? ''
}

// 렌더 대상 단일 배열. grouped(전체 문서)에 인용 번호를 얹은 형태.
type RenderSourceDocument = GroupedSource & {
  footnotes: Array<{
    index: number
    score?: number
  }> // 비어 있으면 비인용(배지 없음)
}
function groupByDocument(sources: SourceInfo[]): GroupedSource[] {
  return Object.values(
    sources.reduce<Record<string, GroupedSource>>((acc, s) => {
      const key = documentKey(s)
      if (!acc[key]) {
        acc[key] = {
          documentId: key,
          title: s.document_title ?? '',
          url: s.source_url,
          chunks: [],
        }
      }
      acc[key].chunks.push({
        page: s.page_number,
        excerpt: s.highlighted_content ?? s.chunk_content,
        score: s.similarity_score,
      })
      return acc
    }, {})
  )
}

export function SourcePanel({ sources, footnotes }: SourcePanelProps) {
  // 배지 통합형: 전체 문서(grouped)를 노출하되, 답변 본문에 인용된 문서에만
  // [n] 배지를 얹는다. 최종 렌더 대상은 renderSourceDocument 배열 하나.

  // 1) footnotes를 "문서키 → 인용 번호 배열"로 뒤집는 임시 인덱스.
  //    한 문서가 여러 문장에서 인용되면 번호가 여러 개 쌓인다.
  const footnoteMap = new Map<string, RenderSourceDocument['footnotes']>()
  for (const fn of footnotes ?? []) {
    const key = documentKey(fn.source)
    const items = footnoteMap.get(key) ?? []
    items.push({
      index: fn.index,
      score: fn.source.similarity_score,
    })
    footnoteMap.set(key, items)
  }

  // 2) grouped(전체 문서, 중복은 이미 문서키로 제거됨)를 한 번 돌며 번호를 얹어
  //    단일 배열로 만든다. 인용 안 된 문서는 footnoteNumbers = [].
  const renderSourceDocument: RenderSourceDocument[] = groupByDocument(sources).map((doc) => ({
    ...doc,
    footnotes: (footnoteMap.get(doc.documentId) ?? []).sort((a, b) => a.index - b.index),
  }))

  // 3) 인용된 문서를 앞으로, 그 안에서는 첫 인용 번호순. 비인용은 기존(관련도) 순 유지.
  renderSourceDocument.sort((a, b) => {
    const aCited = a.footnotes.length > 0
    const bCited = b.footnotes.length > 0
    if (aCited !== bCited) return aCited ? -1 : 1
    if (aCited) return a.footnotes[0].index - b.footnotes[0].index
    return 0
  })

  const onClickDocument = async (documentId: string, title: string) => {
    try {
      const blob = await chatService.downloadDocument(documentId)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = title
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } catch {
      showErrorToast(ErrorCode.DOCUMENT_DOWNLOAD_FAILED)
    }
  }

  if (renderSourceDocument.length === 0) return null

  return (
    <div className="mt-2">
      <div className="flex flex-wrap gap-1.5">
        {renderSourceDocument.map((doc) => {
          const isCited = doc.footnotes.length > 0
          return (
            <button
              type="button"
              key={doc.documentId}
              onClick={(e) => {
                e.preventDefault()
                e.stopPropagation()
                onClickDocument(doc.documentId, doc.title)
              }}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-zinc-100 px-2.5 py-1 text-[11px] font-medium text-zinc-700 transition-colors hover:bg-zinc-200"
            >
              {isCited && (
                <span className="text-accent font-semibold">
                  {doc.footnotes
                    .map(({ index, score }) => {
                      const formattedScore = typeof score === 'number' ? score.toFixed(5) : null
                      return formattedScore ? `[${index}]/${formattedScore}` : `[${index}]`
                    })
                    .join('')}
                </span>
              )}
              <FileText className="size-3 shrink-0 text-zinc-400" />
              <span className="max-w-[200px] truncate">{doc.title}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
