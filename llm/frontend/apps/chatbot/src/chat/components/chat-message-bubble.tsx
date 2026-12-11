'use client'

import { FileText } from 'lucide-react'
import { motion } from 'motion/react'

import { FollowUpPanel } from '@/chat/components/source-follow-up-panel'
import { SourcePanel } from '@/chat/components/source-panel'
import { pickButtonBlock } from 'chat-sdk/lib/pick-button-block'
import { Message, FollowUpQuestions } from 'chat-sdk/types/chat'
import type { SourceInfo } from 'chat-sdk/types/rag'
import { ErrorCode, getErrorMessageOrFallback } from '@/shared/errors'
import { cn } from '@/shared/utils/utils'

import { ChatFeedbackPanel } from './chat-feedback-panel'
import { ChatMarkdownMessage } from './chat-markdown-message'
import { RichContent } from './chat-rich-contents'
import { StreamingDot } from './chat-streaming-dot'
import { LinkPreviewSection } from './link-preview-section'
import { buildFootnotes } from 'chat-sdk/lib/build-footnotes'
import { RichResponseFormat } from 'chat-sdk/types/message'

interface MessageBubbleProps {
  message: Message
  role: string
  onFollowUpClick?: (text: string) => void
  onButtonClick?: (text: string) => void
  sources?: SourceInfo[]
  followUpQuestions?: FollowUpQuestions[]
  isTyping?: boolean
  hasError?: boolean
  errorCode?: string
  metadata: any
  like: number
  streamId?: string
  onResumeClick?: () => void
  reqId?: string

  onRegenerateClick?: () => void
  hideButtonBlock?: boolean
}

export function ChatMessageBubble({
  message,
  role,
  onFollowUpClick,
  onButtonClick,
  sources,
  followUpQuestions,
  isTyping = false,
  hasError = false,
  errorCode,
  metadata,
  like,
  streamId,
  onResumeClick,
  reqId,

  onRegenerateClick,
  hideButtonBlock = false,
}: MessageBubbleProps) {
  const isUser = role === 'user'
  const hasButtonBlock = !!pickButtonBlock(message.richContent)

  // 각주는 text/markdown 응답 + 스트리밍 종료 후에만. json blocks 제외.
  const footnoteEnabled = !isTyping && message.richContent?.format !== RichResponseFormat.Json
  const { markedText, footnotes } = footnoteEnabled
    ? buildFootnotes(message.content ?? '', sources ?? [])
    : { markedText: message.content ?? '', footnotes: [] }

  if (hasError) {
    const errorDescription = getErrorMessageOrFallback(
      errorCode,
      ErrorCode.CHAT_UNKNOWN
    ).description

    return (
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex-1 overflow-y-auto px-7 pb-4 pt-6">
          <div className="max-w-reading mx-auto">
            <div className="mt-2 flex items-center justify-between rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              <div>
                <p className="whitespace-pre-line font-medium">{errorDescription}</p>
              </div>
              {streamId && (
                <button
                  onClick={onResumeClick}
                  className="rounded-md border border-red-200 bg-white px-3 py-1.5 text-sm font-medium text-red-600 shadow-sm hover:bg-red-50"
                >
                  다시 시도
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-w-0 flex-1 flex-col">
      <div className="flex-1 overflow-y-auto px-7 pb-4 pt-6">
        <div className="max-w-reading mx-auto">
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2 }}
          >
            {/* Streaming dots */}
            {message.isStreaming && <StreamingDot />}
            {isUser ? (
              <div className="mb-7 flex justify-end">
                <div className="border-accent max-w-[85%] border-r-2 pr-3.5 text-right text-[14px] leading-[1.6] text-zinc-800">
                  <div className="mb-[3px] text-[11px] uppercase tracking-[0.3px] text-zinc-400">
                    You
                  </div>

                  {message.content}
                  <div className={cn('flex flex-col items-end gap-2 ')}>
                    {/* Attached files (user) */}
                    {message?.attachedFiles && message.attachedFiles.length > 0 && (
                      <div className=" flex flex-wrap justify-end gap-2 ">
                        {message.attachedFiles.map((file) => (
                          <div
                            key={file.id}
                            className="flex items-center gap-2 rounded-lg bg-[#7c5cff] px-3 py-2 text-white"
                          >
                            <FileText className="size-4 shrink-0" />
                            <div className="flex flex-col">
                              <span className="text-xs font-medium leading-tight">{file.name}</span>
                              {(file.size || file.type) && (
                                <span className="text-[10px] text-blue-200">
                                  {file.size ? `${(file.size / 1024 / 1024).toFixed(1)} MB` : ''}
                                  {file.size && file.type ? ' · ' : ''}
                                  {file.type ? file.type.toUpperCase() : ''}
                                </span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="text-[15px] leading-[1.75] text-zinc-900">
                {(message.content || message.richContent || message.isStreaming) && (
                  <div className="flex flex-col gap-4">
                    {message.content && (
                      <div className="rounded-lg border border-zinc-100 px-4 py-3">
                        <ChatMarkdownMessage
                          text={footnoteEnabled ? markedText : message.content}
                          isStreaming={message.isStreaming}
                        />
                      </div>
                    )}

                    {message.richContent && (
                      <RichContent
                        richResponseContent={message.richContent}
                        onButtonClick={onButtonClick}
                        hideButtonBlock={hideButtonBlock}
                      />
                    )}
                    {/* Link preview cards (본문 마크다운에서 추출) */}
                    {!isTyping && message.content && (
                      <LinkPreviewSection
                        markdown={message.content}
                        isStreaming={message.isStreaming}
                      />
                    )}
                    {/* Source chips */}
                    {!isTyping && sources && sources.length > 0 && (
                      <SourcePanel sources={sources} footnotes={footnotes} />
                    )}
                  </div>
                )}

                {/* feedback panel & resume button */}
                {!isUser && !isTyping && (
                  <div className="mt-2 flex items-center gap-4">
                    <ChatFeedbackPanel
                      metadata={metadata}
                      streamId={streamId}
                      like={like}
                      messagePrimaryId={message.messagePrimaryId}
                      reqId={reqId!}
                      langfuseTraceId={message.langfuseTraceId}
                      messageContent={message.content}
                      richContent={message.richContent}
                      onRegenerateClick={onRegenerateClick}
                    />
                  </div>
                )}

                {/* Follow-up questions */}
                {!isUser &&
                  !isTyping &&
                  !hideButtonBlock &&
                  !hasButtonBlock &&
                  followUpQuestions &&
                  followUpQuestions.length > 0 && (
                    <FollowUpPanel questions={followUpQuestions} onSelect={onFollowUpClick} />
                  )}
              </div>
            )}
          </motion.div>
        </div>
      </div>
    </div>
  )
}
