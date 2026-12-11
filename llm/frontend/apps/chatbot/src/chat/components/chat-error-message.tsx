import { useRouter } from 'next/navigation'

import { AlertCircle } from 'lucide-react'

import { ErrorCode, getErrorMessage, type ErrorCodeType } from '@/shared/errors'
import { Button } from '@/shared/ui/atom/button'

import { ChatSessionType } from 'chat-sdk/enums/chat-session-enum'
import { useChat } from 'chat-sdk/hooks/use-chat'

export const ChatErrorMessage = ({
  conversationId,
  errorCode,
}: {
  conversationId: string
  errorCode: ErrorCodeType
}) => {
  const router = useRouter()

  const { deleteConversation } = useChat()

  const onClickHandler = async (conversationId: string) => {
    await deleteConversation(conversationId)
    router.push(`/chat?type=${ChatSessionType.Conversation}`)
  }

  return (
    <div className="flex items-center gap-3 rounded-xl border border-red-100 bg-red-50 p-4 text-red-600">
      <AlertCircle size={18} />
      <span className="text-sm font-bold">{getErrorMessage(errorCode).description}</span>
      {errorCode !== ErrorCode.CHAT_CONVERSATION_LOADING && (
        <Button
          size="sm"
          type="button"
          variant="ghost"
          onClick={() => onClickHandler(conversationId)}
        >
          대화 삭제하고 새로 시작
        </Button>
      )}
    </div>
  )
}
