'use client'

import { useState } from 'react'

import { FileText, MessageSquare } from 'lucide-react'

import { ChatSessionType } from 'chat-sdk/enums/chat-session-enum'
import { useConversationActions } from 'chat-sdk/providers/conversation-action-provider'
import { Conversation } from 'chat-sdk/types/chat'
import { Popover, PopoverContent, PopoverTrigger } from '@/shared/ui/atom/popover'
import { cn } from '@/shared/utils/utils'

import { ChatConversationActionDialog } from './chat-conversation-action-dialog'
import { ConversationActionType } from 'chat-sdk/enums/ui-statement-enum'

interface SidebarItemProps {
  conversation: Conversation
  isActive: boolean
  onClick: () => void
}

export function SidebarItem({ conversation, isActive, onClick }: SidebarItemProps) {
  const [isHovering, setIsHovering] = useState(false)
  const { state, dispatch } = useConversationActions()
  const isTitlePopoverOpen = state.openPopoverId === `title-${conversation.id}`
  const isActionPopoverOpen = state.openPopoverId === `action-${conversation.id}`

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onClick}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault()
          onClick()
        }
      }}
      onMouseOver={() => setIsHovering(true)}
      onMouseOut={() => setIsHovering(false)}
      onFocus={() => setIsHovering(true)}
      onBlur={() => setIsHovering(false)}
      className={cn(
        'group relative mb-px flex cursor-pointer items-center overflow-hidden rounded-md px-3',
        isActive || isActionPopoverOpen || isTitlePopoverOpen
          ? 'bg-[#f0f0f2] py-1.5 text-[13px] font-medium leading-snug text-neutral-900'
          : 'py-1.5 text-[13px] leading-snug text-zinc-600 hover:bg-[#f0f0f2]'
      )}
    >
      <Popover
        open={isTitlePopoverOpen}
        onOpenChange={(open) => {
          dispatch(
            open
              ? { type: ConversationActionType.OpenPopover, id: `title-${conversation.id}` }
              : { type: ConversationActionType.ClosePopover }
          )
        }}
      >
        <PopoverTrigger asChild>
          <span className="flex flex-1 items-center gap-1.5 truncate leading-snug">
            {conversation.type === ChatSessionType.Document ? (
              <FileText className="size-3 shrink-0 text-slate-400" />
            ) : (
              <MessageSquare className="size-3 shrink-0 text-slate-400" />
            )}
            <span className="truncate">{conversation.title}</span>
          </span>
        </PopoverTrigger>
        <PopoverContent
          side="top"
          align="start"
          sideOffset={6}
          className="z-50 w-auto max-w-[200px] break-words rounded-md bg-white px-2 py-1 text-[12px] text-slate-700 shadow-md"
          onOpenAutoFocus={(e) => e.preventDefault()}
        >
          {conversation.title}
        </PopoverContent>
      </Popover>

      <ChatConversationActionDialog
        conversation={conversation}
        popoverId={`action-${conversation.id}`}
        isVisible={isHovering || isActionPopoverOpen}
      />
    </div>
  )
}
