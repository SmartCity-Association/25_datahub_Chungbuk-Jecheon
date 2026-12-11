'use client'
import React from 'react'

import { ErrorBoundary } from 'next/dist/client/components/error-boundary'

import { ExternalLink } from 'lucide-react'

import {
  RichResponseFormat,
  type RichResponse,
  type RichResponseBlocksContent,
} from 'chat-sdk/types/message'

import { InlineButtonOptions } from './inline-button-options'

interface ItemProps {
  key: string
  text: string
}

interface CardItemProps {
  key: string
  text: string
  description?: string
  link?: string
}

interface RichContentProps {
  richResponseContent: RichResponse
  onButtonClick?: (text: string) => void
  hideButtonBlock?: boolean
}

function RichResponseContent({
  richResponseContent,
  onButtonClick,
  hideButtonBlock = false,
}: RichContentProps) {
  const { content, format } = richResponseContent
  // markdown 포맷 rich_response는 message.content와 동일한 값이 내려오므로
  // content가 마크다운 렌더링을 책임지고, 여기서는 중복 렌더링하지 않는다.
  if (format && format === RichResponseFormat.Markdown) return null
  if (typeof content === 'string') return null

  const blocks = (content as RichResponseBlocksContent).blocks

  return blocks?.map((block) => {
    switch (block.type) {
      case 'list':
        return (
          <div key={block.key} className="text-[15px] leading-[1.75] text-zinc-900">
            <ol className="mb-3.5 list-none p-0"></ol>
            <h3 className="mb-2 mt-[18px] text-[14.5px] font-semibold tracking-[-0.2px] text-zinc-900">
              {block.text}
            </h3>
            <ul className="m-0 list-none p-0">
              {block.items?.map((item: ItemProps) => (
                <li
                  key={item.key}
                  className="relative py-1 pl-[18px] text-[14px] leading-[1.65] text-zinc-800"
                >
                  <span className="absolute left-1 top-[13px] h-[5px] w-[5px] rounded-[3px] bg-zinc-300"></span>
                  {item.text}
                </li>
              ))}
            </ul>
          </div>
        )

      case 'card':
        return (
          <div key={block.key} className="text-[15px] leading-[1.75] text-zinc-900">
            {block?.text && (
              <>
                <div className="mb-2 mt-[18px] text-[20px] font-semibold tracking-[-0.2px] text-zinc-900">
                  <h5>{block?.text}</h5>
                </div>
              </>
            )}

            {block?.description ?? (
              <p className="mb-2 mt-[18px] text-[14.5px] tracking-[-0.2px] text-zinc-900">
                {block?.description}
              </p>
            )}

            <div
              className="grid gap-2"
              style={{
                gridTemplateColumns: `repeat(${block.items.length > 3 ? 3 : block.items.length}, 1fr)`,
              }}
            >
              {block.items?.map((card: CardItemProps) => (
                <div
                  key={`rich-response-card-item-${block.key}-${card.key}`}
                  className={`rounded-lg border border-slate-200 bg-white p-4`}
                >
                  <p className="tex-gray-600 mb-2 text-sm font-semibold">{card.text}</p>
                  {card.description ? (
                    <React.Fragment>
                      <div className="mb-2 h-px bg-slate-100" />
                      <p className="whitespace-pre-line text-sm leading-relaxed text-slate-600">
                        {card.description}
                      </p>
                    </React.Fragment>
                  ) : (
                    ''
                  )}
                  {card.link && (
                    <a
                      href={card.link}
                      className="mt-2 inline-flex items-center gap-1 text-xs text-blue-600 hover:underline"
                    >
                      자세히 보기 <ExternalLink className="size-3" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          </div>
        )

      case 'button':
        if (hideButtonBlock) return null
        return (
          <InlineButtonOptions
            key={block.key}
            block={block}
            onSelect={(text) => onButtonClick?.(text)}
          />
        )

      default:
        return null
    }
  })
}

export function RichContent({
  richResponseContent,
  onButtonClick,
  hideButtonBlock,
}: RichContentProps) {
  const fallback_text = richResponseContent?.fallback_text ?? ''
  return (
    <ErrorBoundary fallback={<p>{fallback_text}</p>}>
      <RichResponseContent
        richResponseContent={richResponseContent}
        onButtonClick={onButtonClick}
        hideButtonBlock={hideButtonBlock}
      />
    </ErrorBoundary>
  )
}
