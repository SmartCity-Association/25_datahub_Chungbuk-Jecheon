'use client'

import { FileText, MessageCircle, X } from 'lucide-react'

import { ConversationGroup } from 'chat-sdk/types/chat'
import { APP_TITLE } from 'chat-sdk/constants/app-meta'
import { ScrollArea } from '@/shared/ui/atom/scroll-area'
import { Separator } from '@/shared/ui/atom/separator'
import { cn } from '@/shared/utils/utils'

import { SidebarItem } from './layout-side-bar-item'

interface SidebarProps {
  groups: ConversationGroup[]
  activeConversationId: string | null
  onSelectConversation: (id: string) => void
  onNewConversation: () => void
  onNewDocumentConversation: () => void
  onDeleteConversation?: (id: string) => void
  onRenameConversation?: (id: string, newTitle: string) => void
  isOpen?: boolean
  onClose?: () => void
  isError?: boolean
  onRetry?: () => void
}

export function Sidebar({
  groups,
  activeConversationId,
  onSelectConversation,
  onNewConversation,
  onNewDocumentConversation,
  isOpen = false,
  onClose,
  isError,
  onRetry,
}: SidebarProps) {
  return (
    <aside
      className={cn(
        'bg-muted flex shrink-0 flex-col border-r border-border',
        'fixed inset-y-0 left-0 z-30 w-[280px] transition-transform duration-300',
        'md:relative md:z-auto md:h-full md:w-[248px] md:translate-x-0',
        isOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
      )}
    >
      <div className="flex shrink-0 items-center justify-between p-4">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold leading-tight text-slate-800">{APP_TITLE}</span>
        </div>
        <button
          onClick={onClose}
          className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-200 hover:text-slate-600 md:hidden"
          aria-label="사이드바 닫기"
        >
          <X className="size-4" />
        </button>
      </div>
      <div className="flex shrink-0 flex-col gap-1.5 px-3 pb-3">
        <button
          onClick={onNewConversation}
          className="flex h-8 w-full items-center justify-start gap-1.5 rounded-lg border
                 border-zinc-200 bg-white px-3 text-[13px] font-medium
                 text-foreground transition-colors hover:bg-muted"
        >
          <MessageCircle className="h-[13px] w-[13px]" /> 새 대화
        </button>
        <button
          onClick={onNewDocumentConversation}
          className="flex h-8 w-full items-center justify-start gap-1.5 rounded-lg border
                 border-zinc-200 bg-white px-3 text-[13px] font-medium
                 text-foreground transition-colors hover:bg-muted"
        >
          <FileText className="h-[13px] w-[13px]" /> 문서 기반 질의
        </button>
      </div>
      <Separator className="bg-slate-200" />
      <ScrollArea className="flex-1 overflow-y-auto px-2 pb-4 pt-1">
        <div className="mb-3.5">
          {isError ? (
            <>
              <div className="flex flex-col items-center gap-2 px-3 py-8 text-center">
                <p className="text-faint-foreground text-xs">대화 목록을 불러오지 못했습니다.</p>
                <button onClick={onRetry} className="text-xs text-blue-500 underline">
                  다시 시도
                </button>
              </div>
            </>
          ) : groups.length > 0 ? (
            groups.map((group) => (
              <div key={group.label} className="mb-[14px] max-w-[240px]">
                <p className="text-faint-foreground flex-grow truncate px-2 py-1.5 text-[11px] font-medium tracking-wide">
                  {group.label}
                </p>
                <div className=" space-y-px">
                  {group.items.map((conv) => (
                    <SidebarItem
                      key={conv.id}
                      conversation={conv}
                      isActive={activeConversationId === conv.id}
                      onClick={() => onSelectConversation(conv.id)}
                    />
                  ))}
                </div>
              </div>
            ))
          ) : (
            <div className="flex flex-col items-center gap-2 px-3 py-8 text-center">
              <p className="text-faint-foreground text-xs">대화 목록이 없습니다.</p>
            </div>
          )}
        </div>
      </ScrollArea>
    </aside>
  )
}
