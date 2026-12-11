'use client'
import { useEffect, useState } from 'react'

import { useRouter } from 'next/navigation'

import { Download, Ellipsis, Pencil, Trash2 } from 'lucide-react'

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/shared/ui/atom/alert-dialog'
import { Button } from '@/shared/ui/atom/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogClose,
} from '@/shared/ui/atom/dialog'
import { Input } from '@/shared/ui/atom/input'
import { Popover, PopoverContent, PopoverTrigger } from '@/shared/ui/atom/popover'
import { cn } from '@/shared/utils/utils'

import { ChatExportModalDialog } from './chat-export-modal-dialog'
import { ConversationActionType } from 'chat-sdk/enums/ui-statement-enum'
import { useChat } from 'chat-sdk/hooks/use-chat'
import { useConversationActions } from 'chat-sdk/providers/conversation-action-provider'
import { Conversation } from 'chat-sdk/types/chat'

interface ChatConversationActionDialogProps {
  conversation: Conversation
  popoverId: string
  isVisible?: boolean
  popoverAlign?: 'start' | 'end'
  showExport?: boolean
  redirectOnDelete?: boolean
}

export function ChatConversationActionDialog({
  conversation,
  popoverId,
  isVisible = true,
  popoverAlign,
  showExport,
  redirectOnDelete,
}: ChatConversationActionDialogProps) {
  const router = useRouter()
  const { state, dispatch } = useConversationActions()
  const { deleteConversation, renameConversation } = useChat()

  const isOpen = state.openPopoverId === popoverId
  const isRenameOpen =
    state.renameTarget?.id === conversation.id && state.renameTarget?.sourceId === popoverId
  const isDeleteOpen =
    state.deleteTarget?.id === conversation.id && state.deleteTarget?.sourceId === popoverId

  const [renameValue, setRenameValue] = useState('')
  const [isExportOpen, setIsExportOpen] = useState(false)

  useEffect(() => {
    if (state.renameTarget?.id === conversation.id) {
      setRenameValue(state.renameTarget.name)
    }
  }, [state.renameTarget, conversation.id])

  // rename handler
  const handleRenameConfirm = () => {
    if (state.renameTarget && renameValue.trim()) {
      renameConversation(state.renameTarget.id, renameValue.trim())
    }
    dispatch({ type: ConversationActionType.ClearTarget })
  }

  // delete handler
  const handleDeleteConfirm = async () => {
    if (!state.deleteTarget) return
    const id = state.deleteTarget.id
    dispatch({ type: ConversationActionType.ClearTarget })
    await deleteConversation(id)

    // 목록에서 삭제한 대화방이 현재 활성화된 대화방일 경우
    if (redirectOnDelete || state.currentConversationId === id) {
      router.push(`/chat`)
    }
  }

  return (
    <>
      {/* Popover 액션 메뉴 */}
      <Popover
        open={isOpen}
        onOpenChange={(open) =>
          dispatch(
            open
              ? { type: ConversationActionType.OpenPopover, id: popoverId }
              : { type: ConversationActionType.ClosePopover }
          )
        }
      >
        <PopoverTrigger asChild>
          <button
            onClick={(e) => e.stopPropagation()}
            className={cn(
              'h-5 w-5 items-center justify-center rounded text-slate-400 transition-colors hover:text-slate-600',
              isVisible ? 'flex' : 'hidden'
            )}
          >
            <Ellipsis size={15} strokeWidth={1.8} />
          </button>
        </PopoverTrigger>
        <PopoverContent
          className="z-50 w-36 bg-white p-1 shadow-md"
          align={popoverAlign}
          sideOffset={4}
        >
          <button
            onClick={() =>
              dispatch({
                type: ConversationActionType.SetRenameTarget,
                id: conversation.id,
                name: conversation.title,
                sourceId: popoverId,
              })
            }
            className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-[13px] text-slate-700 hover:bg-slate-100"
          >
            <Pencil size={13} /> 이름변경
          </button>
          <button
            onClick={() =>
              dispatch({
                type: ConversationActionType.SetDeleteTarget,
                id: conversation.id,
                sourceId: popoverId,
              })
            }
            className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-[13px] text-red-500 hover:bg-red-50"
          >
            <Trash2 size={13} /> 삭제
          </button>
          {showExport && (
            <button
              onClick={() => {
                dispatch({ type: ConversationActionType.ClosePopover })
                setIsExportOpen(true)
              }}
              className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-[13px] text-slate-700 hover:bg-slate-100"
            >
              <Download size={13} /> 내보내기
            </button>
          )}
        </PopoverContent>
      </Popover>

      {/* 이름변경 Dialog */}
      <Dialog
        open={isRenameOpen}
        onOpenChange={(open) => {
          if (!open) dispatch({ type: ConversationActionType.ClearTarget })
        }}
      >
        <DialogContent className="max-w-sm bg-white">
          <DialogHeader>
            <DialogTitle>채팅 이름 변경</DialogTitle>
          </DialogHeader>
          <Input
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleRenameConfirm()}
            placeholder="새 이름을 입력하세요"
          />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">취소</Button>
            </DialogClose>
            <Button onClick={handleRenameConfirm} disabled={!renameValue.trim()}>
              변경
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* 삭제 AlertDialog */}
      <AlertDialog
        open={isDeleteOpen}
        onOpenChange={(open) => {
          if (!open) dispatch({ type: ConversationActionType.ClearTarget })
        }}
      >
        <AlertDialogContent className="max-w-[400px] bg-white">
          <AlertDialogTitle>채팅을 삭제하시겠습니까?</AlertDialogTitle>
          <AlertDialogDescription>삭제된 채팅은 복구할 수 없습니다.</AlertDialogDescription>
          <AlertDialogFooter>
            <AlertDialogCancel>취소</AlertDialogCancel>
            <AlertDialogAction
              className="bg-red-600 hover:bg-red-700"
              onClick={handleDeleteConfirm}
            >
              삭제
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* 내보내기 Modal */}
      {showExport && (
        <ChatExportModalDialog
          conversationId={conversation.id}
          conversationTitle={conversation.title}
          open={isExportOpen}
          onOpenChange={setIsExportOpen}
        />
      )}
    </>
  )
}
