'use client'

import { useEffect, useRef, useState } from 'react'

import { FileText, MessageSquareText, MoreHorizontal, Pencil, Trash2 } from 'lucide-react'

import { cn } from '@/lib/utils'

import type { HistoryGroup, HistoryItem } from '../types'

type Props = {
  groups: HistoryGroup[]
  countLabel: string
  activeConversationId: string
  onSelect: (conversationId: string) => void
  onRename?: (conversationId: string, title: string) => void
  onDelete?: (conversationId: string) => void
}

function HistoryRow({
  item,
  isActive,
  menuOpen,
  onToggleMenu,
  onSelect,
  onRename,
  onDelete,
}: {
  item: HistoryItem
  isActive: boolean
  menuOpen: boolean
  onToggleMenu: (open: boolean) => void
  onSelect: (conversationId: string) => void
  onRename?: (conversationId: string, title: string) => void
  onDelete?: (conversationId: string) => void
}) {
  const Icon = item.icon === 'file' ? FileText : MessageSquareText
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(item.title)
  const menuRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!menuOpen) return
    const handle = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) onToggleMenu(false)
    }
    document.addEventListener('mousedown', handle)
    return () => document.removeEventListener('mousedown', handle)
  }, [menuOpen, onToggleMenu])

  useEffect(() => {
    if (editing) inputRef.current?.focus()
  }, [editing])

  const commitRename = () => {
    const next = draft.trim()
    setEditing(false)
    if (next && next !== item.title) onRename?.(item.conversationId, next)
    else setDraft(item.title)
  }

  if (editing) {
    return (
      <div className="border-hairline bg-surface flex items-center gap-2 rounded-[7px] border px-2 py-1.5">
        <Icon className="text-ink-faint size-3.5 shrink-0" strokeWidth={1.7} />
        <input
          ref={inputRef}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') commitRename()
            if (event.key === 'Escape') {
              setDraft(item.title)
              setEditing(false)
            }
          }}
          onBlur={commitRename}
          className="text-ink min-w-0 flex-1 bg-transparent text-[12.5px] outline-none"
        />
      </div>
    )
  }

  return (
    <div
      className={cn(
        'group relative flex items-center gap-1 rounded-[7px] pr-1 transition-colors',
        isActive ? 'bg-surface-muted ring-hairline ring-1' : 'hover:bg-surface-muted'
      )}
    >
      <button
        type="button"
        onClick={() => onSelect(item.conversationId)}
        className="flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left"
      >
        <Icon
          className={cn('h-3.5 w-3.5 shrink-0', isActive ? 'text-brand' : 'text-ink-faint')}
          strokeWidth={1.7}
        />
        <span className="flex min-w-0 flex-1 flex-col">
          <span
            className={cn(
              'min-w-0 truncate text-[12.5px]',
              isActive ? 'text-ink font-medium' : 'text-ink-muted'
            )}
          >
            {item.title}
          </span>
          {/* 오늘이면 HH:MM, 그 외에는 MM-DD (formatHistoryTimestamp) */}
          {item.time && (
            <span className="text-ink-faint tabular text-[10.5px] leading-normal">{item.time}</span>
          )}
        </span>
      </button>

      <div ref={menuRef} className="relative shrink-0">
        <button
          type="button"
          aria-label="대화 메뉴"
          onClick={() => onToggleMenu(!menuOpen)}
          className={cn(
            'text-ink-faint hover:bg-hairline-soft flex h-6 w-6 items-center justify-center rounded-md opacity-0 transition group-hover:opacity-100',
            menuOpen && 'opacity-100'
          )}
        >
          <MoreHorizontal className="size-3.5" strokeWidth={1.7} />
        </button>

        {menuOpen && (
          <div className="border-hairline bg-surface absolute right-0 top-7 z-10 w-32 overflow-hidden rounded-md border py-1 shadow-md">
            <button
              type="button"
              onClick={() => {
                onToggleMenu(false)
                setDraft(item.title)
                setEditing(true)
              }}
              className="text-ink-muted hover:bg-surface-muted flex w-full items-center gap-2 px-2.5 py-1.5 text-left text-[12px]"
            >
              <Pencil className="size-3" strokeWidth={1.7} />
              이름 변경
            </button>
            <button
              type="button"
              onClick={() => {
                onToggleMenu(false)
                if (window.confirm('이 대화를 삭제하시겠습니까?')) onDelete?.(item.conversationId)
              }}
              className="text-danger hover:bg-danger-bg flex w-full items-center gap-2 px-2.5 py-1.5 text-left text-[12px]"
            >
              <Trash2 className="size-3" strokeWidth={1.7} />
              삭제
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

export function ChatHistoryPanel({
  groups,
  countLabel,
  activeConversationId,
  onSelect,
  onRename,
  onDelete,
}: Props) {
  const [openMenuId, setOpenMenuId] = useState<string | null>(null)

  return (
    <div className="border-hairline bg-surface flex min-h-0 flex-1 flex-col overflow-hidden rounded-[10px] border px-3.5 pb-3.5 pt-3">
      <div className="flex items-center justify-between gap-2">
        <div className="text-ink text-[13px] font-semibold -tracking-[0.2px]">채팅 이력</div>
        <span className="text-ink-faint text-[11px]">{countLabel}</span>
      </div>

      <div className="mt-3 flex min-h-0 flex-1 flex-col gap-3.5 overflow-y-auto">
        {groups.map((group) => (
          <div key={group.label}>
            <div className="text-ink-faint px-0.5 pb-1 text-[11px] font-medium tracking-[0.2px]">
              {group.label}
            </div>
            <div className="flex flex-col gap-px">
              {group.items.map((item) => (
                <HistoryRow
                  key={item.id}
                  item={item}
                  isActive={item.conversationId === activeConversationId}
                  menuOpen={openMenuId === item.id}
                  onToggleMenu={(open) => setOpenMenuId(open ? item.id : null)}
                  onSelect={onSelect}
                  onRename={onRename}
                  onDelete={onDelete}
                />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
