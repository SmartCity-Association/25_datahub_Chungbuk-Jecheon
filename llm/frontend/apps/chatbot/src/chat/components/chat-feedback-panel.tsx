'use client'

import { useState } from 'react'

import { useMutation } from '@tanstack/react-query'
import clsx from 'clsx'
import { ThumbsDown, ThumbsUp, Copy, RefreshCw, Check } from 'lucide-react'
import { toast } from 'sonner'

import { useAutoScroll } from '@/chat/providers/auto-scroll-provider'
import { useChatStreaming } from 'chat-sdk/providers/chat-streaming-provider'
import { useCopyToClipboard } from 'chat-sdk/hooks/use-copy-to-clipboard'
import { Button } from '@/shared/ui/atom/button'
import { buildCopyText } from '@/shared/utils/clipboard'

import { FeedbackDislikeDialog } from './feedback-dislike-dialog'
import { useChat } from 'chat-sdk/hooks/use-chat'
import { RichContents } from 'chat-sdk/types/chat'
import { DislikeReason, Rating } from 'chat-sdk/types/feedback'

interface ChatFeedbackPanelProps {
  metadata: any
  like: number
  messagePrimaryId: string
  streamId: string | undefined
  reqId: string
  langfuseTraceId?: string
  messageContent?: string
  richContent?: RichContents

  onRegenerateClick?: () => void
}

export function ChatFeedbackPanel({
  messagePrimaryId,
  like: currentLike,
  streamId,
  reqId,
  messageContent,
  richContent,

  onRegenerateClick,
}: ChatFeedbackPanelProps) {
  const { conversation, dispatchThreads, resumeChatStreaming } = useChatStreaming()
  const { switchAutoScroll, scrollToBottomEnd } = useAutoScroll()
  const conversationId = conversation?.id
  const { createFeedbackMessage } = useChat()
  const [dislikeDialogOpen, setDislikeDialogOpen] = useState(false)
  const { isCopied, copy } = useCopyToClipboard()

  const { mutate, isPending } = useMutation({
    mutationKey: ['API_CHAT_SESSION_LIKE_DISLIKE'],
    mutationFn: createFeedbackMessage,
    onMutate: async (variables) => {
      const targetLike = variables.rating === Rating.Like ? 1 : -1
      const previousLike = currentLike
      const optimisticChanged = previousLike !== targetLike

      // 낙관적 업데이트
      if (optimisticChanged) {
        dispatchThreads({ type: 'like', data: { req_id: reqId, like: targetLike } })
      }
      return { optimisticChanged, previousLike }
    },
    onSuccess: (_data, variables) => {
      if (variables.rating === Rating.Dislike) setDislikeDialogOpen(false)
    },
    onError: (_error, _variables, context) => {
      // 에러 발생 시 롤백
      if (context?.optimisticChanged && context.previousLike !== undefined) {
        dispatchThreads({
          type: 'like',
          data: { req_id: reqId, like: context.previousLike },
        })
      }
    },
  })

  if (!conversationId) return null

  // like = 1  : 좋아요 활성
  // like = -1 : 싫어요 활성
  // like = 0  : 둘 다 선택 가능
  const isLiked = currentLike === 1
  const isDisliked = currentLike === -1

  const likeDisabled = isLiked // 좋아요 눌렀다면 좋아요 다시 클릭 불가
  const handleLikeClick = () => {
    if (likeDisabled) return
    setDislikeDialogOpen(false)
    mutate({
      message_id: messagePrimaryId,
      rating: Rating.Like,
      comment: null,
      dislike_reasons: null,
    })
  }

  const handleDislikeSubmit = (data: {
    dislike_reasons: DislikeReason[]
    comment: string | null
  }) => {
    mutate({
      message_id: messagePrimaryId,
      rating: Rating.Dislike,
      ...data,
    })
  }

  return (
    <div className="flex flex-row gap-1 py-3 text-slate-500">
      <>
        <Button
          key={`${messagePrimaryId}-like`}
          variant="ghost"
          size="icon"
          aria-label="좋아요"
          disabled={likeDisabled || isPending}
          className={clsx(
            'bg-white transition-colors',
            isLiked ? 'text-blue-600 hover:bg-blue-100' : 'hover:bg-blue-100',
            (likeDisabled || isPending) && 'pointer-events-none cursor-not-allowed opacity-40'
          )}
          onClick={handleLikeClick}
        >
          <ThumbsUp size={14} className={clsx(isLiked && 'fill-blue-500 text-blue-500')} />
        </Button>
        <Button
          key={`${messagePrimaryId}-dislike`}
          variant="ghost"
          size="icon"
          aria-label="싫어요"
          disabled={isPending}
          className={clsx(
            'bg-white transition-colors',
            isDisliked ? 'text-blue-600 hover:bg-blue-100' : 'hover:bg-blue-100',
            isPending && 'pointer-events-none cursor-not-allowed opacity-40'
          )}
          onClick={() => {
            setDislikeDialogOpen(true)
          }}
        >
          <ThumbsDown size={14} className={clsx(isDisliked && 'fill-blue-500 text-blue-500')} />
        </Button>
      </>

      <FeedbackDislikeDialog
        open={dislikeDialogOpen}
        submitting={isPending}
        onOpenChange={setDislikeDialogOpen}
        onSubmit={handleDislikeSubmit}
      />

      <Button
        key={`${messagePrimaryId}-copy`}
        variant="ghost"
        size="icon"
        disabled={isCopied}
        aria-label={isCopied ? '복사 완료' : '답변 복사'}
        className="bg-white hover:bg-blue-100"
        onClick={() => {
          const text = buildCopyText(messageContent, richContent)
          if (!text) return
          copy(text)
          toast.success('복사되었습니다.')
        }}
      >
        {isCopied ? <Check size={14} /> : <Copy size={14} />}
      </Button>

      {streamId && messagePrimaryId && onRegenerateClick && (
        <Button
          title="답변 재생성"
          variant="ghost"
          size="icon"
          className="bg-white hover:bg-blue-100"
          key={`${messagePrimaryId}-refresh`}
          onClick={() => {
            switchAutoScroll(true)
            scrollToBottomEnd({ behavior: 'smooth' })
            resumeChatStreaming(streamId, messagePrimaryId)
          }}
        >
          <RefreshCw size={14} />
        </Button>
      )}
    </div>
  )
}
