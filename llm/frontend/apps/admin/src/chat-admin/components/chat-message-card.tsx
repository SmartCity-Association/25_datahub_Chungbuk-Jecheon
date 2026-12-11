import { memo, useState } from 'react'

import { Check, Copy, RotateCcw, ThumbsDown, ThumbsUp } from 'lucide-react'
import { toast } from 'sonner'

import { cn } from '@/lib/utils'

import { ChatLinkPanel } from './chat-link-panel'
import { ChatMarkdown } from './chat-markdown'
import { ChatRichContents } from './chat-rich-contents'
import { ChatSourceChips } from './chat-source-chips'
import { useCopyToClipboard } from '../hooks/use-copy-to-clipboard'
import { useTypewriter } from '../hooks/use-typewriter'
import { buildCopyText } from '../lib/build-copy-text'
import { buildFootnotes } from '../lib/build-footnotes'
import { splitLinkLines, type ExtractedLink } from '../lib/extract-links'

import type {
  AssistantMessage,
  FeedbackRating,
  RichResponse,
  RichResponseBlocksContent,
} from '../types'

/**
 * rich response 안에 button 블록이 있는지. 있으면 그 액션이 곧 추천 질문이라
 * 아래쪽 추천 질문 패널을 따로 그리지 않는다.
 * 대민 챗봇의 `pickButtonBlock`(chat-sdk lib/pick-button-block.ts)과 같은 판정이다.
 */
function hasButtonBlockIn(rich: RichResponse | null | undefined): boolean {
  return hasBlockOfType(rich, 'button')
}

/**
 * rich response 안에 card 블록이 있는지. 생산자(rag-worker rich_response/producer.py)는
 * 본문 목록을 잘라 card 블록을 만들어 두 벌이 겹치므로, 있으면 본문을 그리지 않는다.
 */
function hasCardBlockIn(rich: RichResponse | null | undefined): boolean {
  return hasBlockOfType(rich, 'card')
}

function hasBlockOfType(rich: RichResponse | null | undefined, type: 'button' | 'card'): boolean {
  if (!rich) return false
  const content = rich.content
  if (typeof content === 'string') return false
  return ((content as RichResponseBlocksContent).blocks ?? []).some((block) => block.type === type)
}

function uniqueByUrl(links: ExtractedLink[]): ExtractedLink[] {
  const seen = new Set<string>()
  return links.filter((link) => !seen.has(link.url) && Boolean(seen.add(link.url)))
}

/** 좋아요·아쉬워요 버튼 노출 여부. 어드민에서는 피드백을 받지 않아 숨긴다. */
const SHOW_FEEDBACK_BUTTONS = false

type Props = {
  message: AssistantMessage
  onFeedback?: (messageId: string, rating: FeedbackRating) => void
  /** 추천 질문과 rich 블록 버튼 모두 "이 문구로 다시 질문" 동작이라 하나로 받는다. */
  onFollowUp?: (question: string) => void
  /** 같은 질문을 다시 보내 답변을 새로 만든다. */
  onRetry?: () => void
  /** 마지막 답변이고 스트리밍 중이 아닐 때만 true. 버튼 노출 조건이다. */
  canRetry?: boolean
  /** 현재 스트리밍 중인 마지막 어시스턴트 카드면 true. 타자기 효과로 본문을 점진 렌더한다. */
  animate?: boolean
}

function Footnote({ value }: { value: number }) {
  return (
    <span className="text-brand-text bg-hairline-soft ml-[3px] inline-flex h-[15px] min-w-[15px] items-center justify-center rounded align-[2px] text-[10px] font-semibold">
      {value}
    </span>
  )
}

function ChatMessageCardBase({
  message,
  onFeedback,
  onFollowUp,
  onRetry,
  canRetry = false,
  animate = false,
}: Props) {
  const [rating, setRating] = useState<FeedbackRating | null>(null)
  const { isCopied, copy } = useCopyToClipboard()

  // 스트리밍 중에는 sections가 보통 하나로 몰려 온다. 전체 본문을 이어 붙여
  // 타자기로 드러내고, 다 드러난 뒤에는 heading·footnote가 있는 원래 구조로 렌더한다.
  const fullText = message.sections.map((section) => section.text).join('\n\n')
  const typed = useTypewriter(fullText, animate)

  // 실패한 턴. 판단은 서버가 남긴 status 로만 한다 — 본문이 비었는지로 추측하면
  // 실패했는데 일부 본문이 남은 경우를 놓친다. 빈 말풍선에 피드백 버튼만 달리면
  // "답변이 왔는데 내용이 없다"로 읽히므로 사유를 적고 평가 수단을 감춘다.
  const isFailed = message.status === 'failed'
  const isTyping = typed.length < fullText.length
  const hasButtonBlock = hasButtonBlockIn(message.richResponse)

  // 타자기가 끝나면 "이름: 주소" 링크 줄을 본문에서 떼어 "관련 링크" 패널로 옮긴다.
  // 문장 속 링크는 본문에 남는다. 스트리밍 중에는 원문 그대로 보여 준다.
  const linkSplits =
    isTyping || isFailed ? null : message.sections.map((section) => splitLinkLines(section.text))
  const sectionTexts = linkSplits
    ? linkSplits.map((split) => split.body)
    : message.sections.map((section) => section.text)
  const links = uniqueByUrl(linkSplits?.flatMap((split) => split.links) ?? [])
  const bodyEmpty =
    sectionTexts.every((text) => !text.trim()) && message.sections.every((s) => !s.heading)

  // 타자기가 도는 동안은 본문을 보여 주고, 끝난 뒤 card 블록이 있거나 링크 줄만 있던 본문이면
  // 본문 상자를 숨긴다.
  const hideBody = !isTyping && !isFailed && (hasCardBlockIn(message.richResponse) || bodyEmpty)

  // 각주는 대민 챗봇과 같이 텍스트·마크다운 응답이고 타자기가 끝난 뒤에만 붙인다.
  // 어드민 답변은 sections가 하나로 오므로, 하나일 때만 본문에 마커를 넣는다.
  const footnoteEnabled =
    !isTyping && message.richResponse?.format !== 'json' && message.sections.length === 1
  const displayText = sectionTexts.join('\n\n')
  const { markedText, footnotes } = footnoteEnabled
    ? buildFootnotes(displayText, message.rawSources ?? [])
    : { markedText: displayText, footnotes: [] }

  const submit = (next: FeedbackRating) => {
    if (!message.messageId || rating === next) return
    setRating(next)
    onFeedback?.(message.messageId, next)
  }

  const handleCopy = async () => {
    const text = buildCopyText(message)
    if (!text) return
    // 전역 Toaster는 상단 중앙이다. 복사 토스트만 대민 챗봇처럼 우측에 띄운다.
    if (await copy(text)) toast.success('복사되었습니다.', { position: 'top-right' })
    else toast.error('복사에 실패했습니다.', { position: 'top-right' })
  }

  return (
    <div className="text-ink flex flex-col gap-4 text-[13.5px] leading-[1.7]">
      <div className={cn('border-hairline-soft rounded-md border px-4 py-3', hideBody && 'hidden')}>
        {isFailed ? (
          <p className="text-ink-faint text-[13px]">
            답변을 받지 못했습니다. 응답이 중단되었거나 저장되지 않은 대화입니다.
          </p>
        ) : isTyping ? (
          <ChatMarkdown content={typed} />
        ) : (
          message.sections.map((section, index) => (
            <div key={index}>
              {section.heading ? (
                <p className="mb-1.5 mt-2.5 font-semibold first:mt-0">{section.heading}</p>
              ) : null}
              <div className={section.heading ? 'text-ink-muted' : ''}>
                <ChatMarkdown content={footnoteEnabled ? markedText : sectionTexts[index]} />
                {section.footnote ? <Footnote value={section.footnote} /> : null}
              </div>
            </div>
          ))
        )}
      </div>

      {message.richResponse ? (
        <ChatRichContents richResponse={message.richResponse} onAction={onFollowUp} />
      ) : null}

      <ChatLinkPanel links={links} />

      <ChatSourceChips sources={message.sources} footnotes={footnotes} />

      {/* button 블록이 있으면 추천 질문 패널을 그리지 않는다 — 생산자가 같은 follow-up
          질문으로 블록 액션을 만들기 때문에 두 벌이 겹쳐 보였다(실측 3개 → 6개).
          대민 챗봇도 같은 가드를 둔다(chat-message-bubble.tsx 의 !hasButtonBlock). */}
      {!hasButtonBlock && message.followUps && message.followUps.length > 0 ? (
        <div className="flex flex-col items-start gap-1.5">
          {message.followUps.map((question) => (
            <button
              key={`${message.id}-fu-${question}`}
              type="button"
              onClick={() => onFollowUp?.(question)}
              disabled={!onFollowUp}
              className="border-hairline bg-surface text-ink-muted hover:bg-surface-muted rounded-full border px-3 py-1.5 text-left text-[12.5px] transition-colors disabled:opacity-40"
            >
              {question}
            </button>
          ))}
        </div>
      ) : null}

      <div className="flex items-center gap-3.5">
        <div className={cn('flex items-center gap-2', isFailed && 'hidden')}>
          {SHOW_FEEDBACK_BUTTONS ? (
            <>
              <button
                type="button"
                onClick={() => submit('like')}
                disabled={!message.messageId}
                className={cn(
                  'flex h-[26px] items-center gap-1.5 rounded-md border px-2.5 text-[11.5px] transition-colors disabled:opacity-40',
                  rating === 'like'
                    ? 'border-brand bg-brand-soft text-brand-text'
                    : 'border-hairline bg-surface text-ink-muted hover:bg-surface-muted'
                )}
              >
                <ThumbsUp
                  className={cn(
                    'h-[13px] w-[13px]',
                    rating === 'like' ? 'text-brand' : 'text-ink-subtle'
                  )}
                  strokeWidth={1.7}
                />
                좋아요
              </button>
              <button
                type="button"
                onClick={() => submit('dislike')}
                disabled={!message.messageId}
                className={cn(
                  'flex h-[26px] items-center gap-1.5 rounded-md border px-2.5 text-[11.5px] transition-colors disabled:opacity-40',
                  rating === 'dislike'
                    ? 'border-danger bg-danger-bg text-danger'
                    : 'border-hairline bg-surface text-ink-muted hover:bg-surface-muted'
                )}
              >
                <ThumbsDown
                  className={cn(
                    'h-[13px] w-[13px]',
                    rating === 'dislike' ? 'text-danger' : 'text-ink-subtle'
                  )}
                  strokeWidth={1.7}
                />
                아쉬워요
              </button>
            </>
          ) : null}
          {!animate && !isTyping ? (
            <button
              type="button"
              aria-label={isCopied ? '복사 완료' : '복사하기'}
              title={isCopied ? '복사 완료' : '복사하기'}
              onClick={handleCopy}
              disabled={isCopied}
              className="border-hairline bg-surface text-ink-subtle hover:bg-surface-muted flex h-[26px] w-[26px] items-center justify-center rounded-md border transition-colors"
            >
              {isCopied ? (
                <Check className="h-[13px] w-[13px]" strokeWidth={1.7} />
              ) : (
                <Copy className="h-[13px] w-[13px]" strokeWidth={1.7} />
              )}
            </button>
          ) : null}
          {canRetry ? (
            <button
              type="button"
              onClick={() => onRetry?.()}
              className="border-hairline bg-surface text-ink-muted hover:bg-surface-muted flex h-[26px] items-center gap-1.5 rounded-md border px-2.5 text-[11.5px] transition-colors"
            >
              <RotateCcw className="text-ink-subtle h-[13px] w-[13px]" strokeWidth={1.7} />
              다시 시도
            </button>
          ) : null}
        </div>
        {message.meta ? (
          <span className="text-ink-faint font-mono text-[10.5px]">
            {message.meta.latency} · {message.meta.tokens}
          </span>
        ) : null}
      </div>
    </div>
  )
}

/**
 * 스트리밍 중에는 마지막 카드만 내용이 바뀐다. message는 매 렌더 새 객체이고
 * 콜백도 새 참조라 기본 비교로는 스킵되지 않아, 내용 스냅샷으로만 비교한다.
 * (콜백은 동작이 고정이라 참조 변화는 무시한다.)
 */
export const ChatMessageCard = memo(
  ChatMessageCardBase,
  (prev, next) =>
    prev.animate === next.animate &&
    // canRetry는 마지막 카드가 바뀔 때 함께 바뀐다. 비교에서 빠지면 이전 답변에
    // "다시 시도"가 남는다.
    prev.canRetry === next.canRetry &&
    JSON.stringify(prev.message) === JSON.stringify(next.message)
)
