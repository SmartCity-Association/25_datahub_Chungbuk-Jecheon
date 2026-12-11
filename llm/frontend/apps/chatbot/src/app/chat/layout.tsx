'use client'

import React, { useState } from 'react'

import { usePathname, useRouter } from 'next/navigation'

import { Toaster } from 'sonner'

import { Sidebar } from '@/chat/components/layout-side-bar'
import { useChat } from 'chat-sdk/hooks/use-chat'
import { ChatReadinessProvider } from 'chat-sdk/providers/chat-readiness-provider'
import { ConversationActionsProvider } from 'chat-sdk/providers/conversation-action-provider'
import { fileAttachmentState } from 'chat-sdk/lib/file-attachment-state'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/shared/ui/atom/alert-dialog'
import { ErrorBoundary } from '@/shared/ui/common/error-boundary'
import { TopBar } from '@/shared/ui/common/top-bar-nav'

function AppCrashFallback() {
  return (
    <div className="flex h-screen flex-col items-center justify-center gap-3">
      <p className="text-faint-foreground text-sm">예상치 못한 오류가 발생했습니다.</p>
      <button onClick={() => window.location.reload()} className="text-xs text-blue-500 underline">
        새로고침
      </button>
    </div>
  )
}

function ChatLayoutInner({ children }: { children: React.ReactNode }) {
  const router = useRouter()
  const pathname = usePathname()
  const [isSidebarOpen, setIsSidebarOpen] = useState(false)
  const [pendingPath, setPendingPath] = useState<string | null>(null)
  const { isError, refetch, conversationGroups, deleteConversation, renameConversation } = useChat()

  const navigate = (path: string) => {
    if (fileAttachmentState.getHasFiles()) {
      setPendingPath(path)
    } else {
      router.push(path)
    }
  }

  const handleConfirmNavigation = () => {
    if (pendingPath) {
      router.push(pendingPath)
      setPendingPath(null)
    }
  }

  const handleNewConversation = () => {
    navigate('/chat?type=CONVERSATION')
    setIsSidebarOpen(false)
  }

  const handleNewDocumentConversation = () => {
    navigate('/chat?type=DOCUMENT')
    setIsSidebarOpen(false)
  }

  const handleDeleteConversation = async (id: string) => {
    await deleteConversation(id)
    if (activeConversationId === id) router.push('/chat')
  }

  const handleSelectConversation = (id: string) => {
    navigate(`/chat/${id}`)
    setIsSidebarOpen(false)
  }

  const activeConversationId = pathname.startsWith('/chat/') ? pathname.replace('/chat/', '') : null

  return (
    <div className="bg-background text-foreground flex h-screen">
      <Toaster position="top-right" richColors />
      <Sidebar
        isOpen={isSidebarOpen}
        groups={conversationGroups}
        activeConversationId={activeConversationId}
        onSelectConversation={(id) => {
          handleSelectConversation(id)
        }}
        onNewConversation={handleNewConversation}
        onNewDocumentConversation={handleNewDocumentConversation}
        onDeleteConversation={(id) => {
          handleDeleteConversation(id)
        }}
        onRenameConversation={renameConversation}
        isError={isError}
        onRetry={refetch}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onMenuClick={() => setIsSidebarOpen(true)} />
        <main className="flex-1 overflow-hidden">{children}</main>
      </div>

      <AlertDialog open={!!pendingPath} onOpenChange={(open) => !open && setPendingPath(null)}>
        <AlertDialogContent className="bg-white text-slate-900">
          <AlertDialogHeader>
            <AlertDialogTitle className="text-slate-900">페이지를 이동할까요?</AlertDialogTitle>
            <AlertDialogDescription className="text-slate-500">
              업로드된 문서가 있습니다. 다른 페이지로 이동하면 첨부된 파일이 삭제됩니다.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="border-slate-200 text-slate-700">취소</AlertDialogCancel>
            <AlertDialogAction onClick={handleConfirmNavigation}>이동</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

export default function ChatLayout({ children }: { children: React.ReactNode }) {
  return (
    <ErrorBoundary fallback={<AppCrashFallback />}>
      <ChatReadinessProvider>
        <ConversationActionsProvider>
          <ChatLayoutInner>{children}</ChatLayoutInner>
        </ConversationActionsProvider>
      </ChatReadinessProvider>
    </ErrorBoundary>
  )
}
