'use client'

import { ArrowRight, Check, List, MessageSquare } from 'lucide-react'

import type {
  RichResponse,
  RichResponseBlock,
  RichResponseBlocksContent,
  RichResponseButtonBlock,
  RichResponseCardBlock,
  RichResponseListBlock,
} from '../types'

type Props = {
  richResponse: RichResponse
  /** 버튼 클릭 시 그 문구를 그대로 다음 질문으로 보낸다. */
  onAction?: (text: string) => void
}

/** 연속한 card 블록은 패널 하나의 격자로 묶어 그린다. */
type RenderGroup =
  | { kind: 'cards'; key: string; blocks: RichResponseCardBlock[] }
  | { kind: 'single'; key: string; block: RichResponseListBlock | RichResponseButtonBlock }

const BUTTON_HEADER = '아래의 버튼을 선택해보세요.'

function groupBlocks(blocks: RichResponseBlock[]): RenderGroup[] {
  const groups: RenderGroup[] = []
  for (const block of blocks) {
    if (block.type === 'card') {
      const last = groups[groups.length - 1]
      if (last?.kind === 'cards') last.blocks.push(block)
      else groups.push({ kind: 'cards', key: `cards-${block.key}`, blocks: [block] })
    } else if (block.type === 'list' || block.type === 'button') {
      groups.push({ kind: 'single', key: block.key, block })
    }
  }
  return groups
}

/** 3개 이하면 그 수만큼, 4개 이상이면 3열. */
function cardGridClass(count: number): string {
  if (count <= 1) return 'grid-cols-1'
  if (count === 2) return 'grid-cols-1 sm:grid-cols-2'
  return 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3'
}

function ListBlock({ block }: { block: RichResponseListBlock }) {
  const items = block.items ?? []
  return (
    <div className="border-hairline bg-surface-muted flex flex-col gap-2.5 rounded-xl border px-4 py-3.5">
      <div className="flex items-center gap-2">
        <List className="text-brand-700 size-4" strokeWidth={2} aria-hidden />
        <p className="text-ink text-[13.5px] font-semibold">{block.text}</p>
        <span className="text-ink-subtle ml-auto text-[12px]">{items.length}개</span>
      </div>
      <ol className="m-0 flex list-none flex-col p-0">
        {items.map((item, index) => (
          <li
            key={item.key}
            className="border-hairline text-ink flex items-center gap-2.5 border-t py-2 text-[13px] leading-[1.6]"
          >
            <span className="bg-brand-100 text-brand-700 flex size-[22px] shrink-0 items-center justify-center rounded-md text-[12px] font-semibold">
              {index + 1}
            </span>
            {item.text}
          </li>
        ))}
      </ol>
    </div>
  )
}

/**
 * card 블록 묶음. 생산자(rag-worker rich_response/producer.py)는 답변 목록 한 줄마다
 * card 블록을 하나씩 만든다. items·actions는 그리지 않고 제목과 설명만 표시한다.
 */
function CardGroup({ blocks }: { blocks: RichResponseCardBlock[] }) {
  return (
    <div
      className={`border-hairline bg-surface-muted grid gap-2.5 rounded-xl border p-3 ${cardGridClass(blocks.length)}`}
    >
      {blocks.map((block) => (
        <div
          key={block.key}
          className={`border-hairline bg-surface flex flex-col gap-1.5 rounded-lg border px-4 py-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.06),0_2px_8px_rgba(15,23,42,0.05)] ${
            block.description ? '' : 'justify-center'
          }`}
        >
          <p className="text-ink text-[14px] font-semibold leading-snug">{block.text}</p>
          {block.description ? (
            <p className="text-ink-muted flex items-start gap-1.5 text-[12.5px] leading-[1.6]">
              <Check
                className="text-brand-700 mt-[3px] size-3 shrink-0"
                strokeWidth={2.4}
                aria-hidden
              />
              <span>{block.description}</span>
            </p>
          ) : null}
        </div>
      ))}
    </div>
  )
}

/**
 * button 블록의 `text`는 생산자가 답변의 첫 문장으로 만들어 본문과 겹치므로 그리지 않고
 * 고정 안내 문구를 쓴다.
 */
function ButtonBlock({
  block,
  onAction,
}: {
  block: RichResponseButtonBlock
  onAction?: (text: string) => void
}) {
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-1.5">
        <MessageSquare className="text-brand-700 size-3.5" strokeWidth={2} aria-hidden />
        <span className="text-brand-700 text-[12px] font-semibold">{BUTTON_HEADER}</span>
      </div>
      <div className="flex flex-wrap gap-2">
        {block.actions?.map((action) => (
          <button
            key={`${block.key}-${action.key}`}
            type="button"
            onClick={() => onAction?.(action.text)}
            disabled={!onAction}
            className="border-brand-200 bg-brand-50 text-brand-700 hover:bg-brand-100 inline-flex min-h-10 items-center gap-1.5 rounded-full border px-4 py-2 text-[13px] font-semibold transition-colors disabled:opacity-40"
          >
            {action.text}
            <ArrowRight className="size-3.5" strokeWidth={2.2} aria-hidden />
          </button>
        ))}
      </div>
    </div>
  )
}

/**
 * chat-api rich_response 블록 렌더러.
 *
 * `apps/chatbot/src/chat/components/chat-rich-contents.tsx`를 admin 디자인 토큰에 맞춰 옮긴 것이다.
 * admin은 chat-sdk에 의존하지 않기로 해서 타입도 `chat-admin/types.ts`에 미러해 두었다
 * (계약이 바뀌면 두 곳을 함께 고쳐야 한다).
 *
 * markdown/text 포맷은 본문(message.sections)과 같은 값이 내려오므로 여기서 렌더하지 않는다.
 * Rich 블록은 회색 패널과 brand 색으로 Markdown 본문과 구분한다.
 */
export function ChatRichContents({ richResponse, onAction }: Props) {
  const { content, format } = richResponse
  if (format === 'markdown' || format === 'text') return null
  if (typeof content === 'string') return null

  const blocks = (content as RichResponseBlocksContent).blocks ?? []
  if (blocks.length === 0) return null

  return (
    <div className="flex flex-col gap-3">
      {groupBlocks(blocks).map((group) => {
        if (group.kind === 'cards') return <CardGroup key={group.key} blocks={group.blocks} />
        if (group.block.type === 'list') return <ListBlock key={group.key} block={group.block} />
        return <ButtonBlock key={group.key} block={group.block} onAction={onAction} />
      })}
    </div>
  )
}
