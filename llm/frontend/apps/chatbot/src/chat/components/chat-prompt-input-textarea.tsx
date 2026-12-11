'use client'

import { useAutoResizeTextarea } from 'chat-sdk/hooks/use-auto-resize-textarea'
import { cn } from '@/shared/utils/utils'

import { useChatPromptInputContext } from './chat-prompt-input-context'

export const ChatPromptInputTextarea = () => {
  const {
    value,
    setValue,
    textareaRef,
    inputDisabled,
    isValueEmpty,
    handleSubmit,
    props: { textarea, placeholder },
  } = useChatPromptInputContext()

  useAutoResizeTextarea(textareaRef, value)

  return (
    <textarea
      name="prompt-input"
      ref={textareaRef}
      value={value}
      maxLength={2000}
      onChange={(e) => setValue(e.target.value)}
      onKeyDown={(e) => {
        // 한글 입력 이벤트 처리
        if (e.nativeEvent.isComposing) return

        if (e.key === 'Enter') {
          if (e.shiftKey) return
          e.preventDefault()
          if (!isValueEmpty) handleSubmit()
        }
      }}
      className={cn(
        'text-inactive min-h-[10px] flex-1 py-1 text-sm',
        'flex-1 resize-none border-none bg-transparent outline-none',
        'leading-[24px] placeholder:truncate placeholder:text-gray-400',
        'no-scrollbar max-h-[280px] min-h-9 overflow-y-auto py-2',
        'disabled:cursor-not-allowed disabled:bg-transparent',
        textarea?.className
      )}
      placeholder={placeholder}
      disabled={inputDisabled}
      rows={1}
    />
  )
}
