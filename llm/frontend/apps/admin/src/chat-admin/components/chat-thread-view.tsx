'use client'

import { useCallback, useEffect, useLayoutEffect, useRef } from 'react'

import { ChatMessageCard } from './chat-message-card'

import type { ChatMessage, FeedbackRating } from '../types'

type Props = {
  messages: ChatMessage[]
  /** 질의 전송 후 응답 스트림이 시작되기 전이면 대기 표시를 띄운다. */
  isBusy?: boolean
  onFeedback?: (messageId: string, rating: FeedbackRating) => void
  onFollowUp?: (question: string) => void
  /** 마지막 답변을 다시 생성한다. 마지막 어시스턴트 카드에만 버튼이 붙는다. */
  onRetry?: () => void
  /**
   * 문서 기반 질의면 빈 화면 안내를 "문서 먼저"로 바꾼다.
   * 대민 챗봇이 ChatDocumentEmptyState 로 분기하는 것과 같은 처리다(apps/chatbot chat/page.tsx).
   */
  isDocumentSession?: boolean
  /** 문서 기반 질의에서 업로드가 끝난 첨부 수. 안내 문구를 "업로드하세요"에서 "질문하세요"로 바꾼다. */
  attachedFileCount?: number
  /** 업로드/인제스트 진행 중이면 준비 중임을 알린다. */
  isPreparingFiles?: boolean
  /** 준비 중인 파일 이름. 안내 문구 위에 무엇을 올렸는지 같이 보여준다. */
  preparingFileNames?: string[]
  /** 더 오래된 메시지가 서버에 남아 있으면(has_next) 위로 스크롤할 때 더 불러온다. */
  hasOlderMessages?: boolean
  /** 이전 페이지를 불러오는 중이면 상단에 표시하고 중복 요청을 막는다. */
  isLoadingOlderMessages?: boolean
  onLoadOlderMessages?: () => void
}

/** 상단에서 이 거리 안으로 들어오면 이전 페이지를 불러온다. */
const LOAD_OLDER_THRESHOLD_PX = 80

/** "…" 대기 표시. 응답 첫 토큰이 오기 전 단계에서만 보인다. */
function PendingIndicator() {
  return (
    <div className="text-ink flex flex-col gap-4 text-[13.5px] leading-[1.7]">
      <div className="border-hairline-soft flex w-fit items-center gap-1 rounded-md border px-4 py-3">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="bg-ink-faint inline-block size-1.5 animate-bounce rounded-full"
            style={{ animationDelay: `${i * 0.15}s` }}
          />
        ))}
      </div>
    </div>
  )
}

export function ChatThreadView({
  messages,
  isBusy = false,
  onFeedback,
  onFollowUp,
  onRetry,
  isDocumentSession = false,
  attachedFileCount = 0,
  isPreparingFiles = false,
  preparingFileNames = [],
  hasOlderMessages = false,
  isLoadingOlderMessages = false,
  onLoadOlderMessages,
}: Props) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const contentRef = useRef<HTMLDivElement>(null)
  /** 이전 페이지 요청 직전의 스크롤 좌표. 앞에 붙은 높이만큼 보정해 읽던 위치를 유지한다. */
  const anchorRef = useRef<{ height: number; top: number } | null>(null)

  // 마지막 메시지가 사용자 질문이면(어시스턴트 응답 아직 없음) 대기 표시를 붙인다.
  const lastMessage = messages[messages.length - 1]
  // 첫 토큰이 오기 전의 어시스턴트 메시지는 카드로 그리지 않는다. 본문이 비어 있는데도
  // 카드를 그리면 빈 말풍선과 피드백 버튼이 먼저 뜨고, 답변이 이미 끝난 것처럼 읽힌다.
  const isAwaitingFirstToken = (message?: ChatMessage) =>
    message?.role === 'assistant' &&
    !message.richResponse &&
    message.sections.every((section) => !section.text.trim())

  const showPending = isBusy && (lastMessage?.role === 'user' || isAwaitingFirstToken(lastMessage))
  const visibleMessages =
    showPending && lastMessage?.role === 'assistant' ? messages.slice(0, -1) : messages
  // 타자기·다시 시도는 실제로 그려지는 마지막 카드 기준이어야 한다.
  const lastIndex = visibleMessages.length - 1

  // 타자기 효과로 렌더 높이가 프레임마다 늘어난다. 길이 스칼라만으로는 못 따라가서
  // 내부 컨텐츠 높이 변화를 ResizeObserver로 감지해 하단에 붙어 따라간다.
  // 사용자가 위로 스크롤해 읽는 중이면(하단 근처가 아니면) 강제로 내리지 않는다.
  useEffect(() => {
    const scrollEl = scrollRef.current
    const contentEl = contentRef.current
    if (!scrollEl || !contentEl || typeof ResizeObserver === 'undefined') return

    const NEAR_BOTTOM_PX = 120
    const observer = new ResizeObserver(() => {
      const distanceFromBottom = scrollEl.scrollHeight - scrollEl.scrollTop - scrollEl.clientHeight
      if (distanceFromBottom <= NEAR_BOTTOM_PX) {
        scrollEl.scrollTop = scrollEl.scrollHeight
      }
    })
    observer.observe(contentEl)
    return () => observer.disconnect()
  }, [])

  /**
   * 하단 고정은 "마지막 메시지가 바뀔 때"만 한다.
   *
   * 예전에는 messages.length를 봤는데, 위로 스크롤해 이전 메시지를 앞에 붙여도 길이가
   * 늘어 화면이 맨 아래로 튀었다. 앞에 붙는 경우 마지막 메시지 id는 그대로다.
   */
  const lastMessageId = lastMessage?.id
  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [lastMessageId, showPending])

  /**
   * 앞에 붙은 만큼 스크롤을 내려 읽던 위치를 유지한다.
   * 브라우저는 prepend 시 scrollTop을 그대로 두기 때문에 보정하지 않으면 맨 위로 밀린다.
   * 페인트 전에 끝내야 깜빡이지 않으므로 useLayoutEffect를 쓴다.
   */
  useLayoutEffect(() => {
    // 로딩 중에는 상단 표시가 높이를 차지하므로 끝난 뒤에 한 번만 보정한다.
    if (isLoadingOlderMessages) return
    const el = scrollRef.current
    const anchor = anchorRef.current
    if (!el || !anchor) return
    // 더 받은 게 없어도(빈 페이지) 앵커는 버린다. 남겨두면 다음 보정이 엉뚱해진다.
    anchorRef.current = null
    const added = el.scrollHeight - anchor.height
    if (added > 0) el.scrollTop = anchor.top + added
  }, [messages, isLoadingOlderMessages])

  /** 이전 페이지 요청. 스크롤 트리거와 "화면이 안 찼을 때" 트리거가 함께 쓴다. */
  const requestOlderMessages = useCallback(() => {
    const el = scrollRef.current
    if (!el || !onLoadOlderMessages) return
    if (!hasOlderMessages || isLoadingOlderMessages) return
    anchorRef.current = { height: el.scrollHeight, top: el.scrollTop }
    onLoadOlderMessages()
  }, [hasOlderMessages, isLoadingOlderMessages, onLoadOlderMessages])

  const handleScroll = useCallback(() => {
    const el = scrollRef.current
    if (!el) return
    if (el.scrollTop > LOAD_OLDER_THRESHOLD_PX) return
    requestOlderMessages()
  }, [requestOlderMessages])

  /**
   * 받아온 메시지가 화면을 채우지 못하면 스크롤 자체가 생기지 않는다. 그러면 onScroll이
   * 한 번도 발생하지 않아 이전 페이지를 영영 못 부른다(페이지 크기가 작거나 메시지가
   * 짧을 때 실제로 재현된다). 스크롤이 생길 때까지 이어서 채운다.
   */
  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    // 커밋 직후 재면 방금 붙은 카드의 높이가 아직 반영되지 않아 "안 찼다"로 읽힌다.
    // 그러면 스크롤이 생긴 뒤에도 다음 페이지를 계속 불러 과다 요청이 된다(실측 10페이지).
    // 레이아웃이 끝난 다음 프레임에 재서 한 페이지씩만 보충한다.
    // 취소하지 않는다. 이 효과는 렌더마다 다시 걸리는데, 취소하면 다음 렌더가
    // 직전 프레임을 지워 보충이 한 번에 멈춘다. 중복 요청은 아래 가드가 막는다.
    requestAnimationFrame(() => {
      const target = scrollRef.current
      if (!target) return
      if (target.scrollHeight > target.clientHeight) return
      requestOlderMessages()
    })
  }, [messages, requestOlderMessages])

  if (messages.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-2 px-7">
        {/* 준비 중에는 무엇을 올렸는지 파일명을 문구 위에 먼저 보여준다. */}
        {isDocumentSession && isPreparingFiles && preparingFileNames.length > 0 ? (
          <div className="flex max-w-full flex-col items-center gap-1">
            {preparingFileNames.map((name) => (
              <span
                key={name}
                className="text-ink-muted max-w-full truncate text-[13px] font-medium"
              >
                {name}
              </span>
            ))}
          </div>
        ) : null}
        <p className="text-ink-faint text-[13px]">
          {!isDocumentSession
            ? '아래에 메시지를 입력해 대화를 시작하세요.'
            : isPreparingFiles
              ? '문서를 준비하고 있습니다. 잠시만 기다려 주세요.'
              : attachedFileCount > 0
                ? `문서 ${attachedFileCount}건이 준비되었습니다. 이제 질문을 입력해 보세요.`
                : '먼저 문서를 업로드한 후 질의를 시작해보세요.'}
        </p>
      </div>
    )
  }

  return (
    <div ref={scrollRef} onScroll={handleScroll} className="min-h-0 flex-1 overflow-y-auto">
      <div ref={contentRef} className="flex flex-col gap-[26px] px-7 pb-2 pt-[26px]">
        {/* 이전 메시지 로딩/끝 표시. 자리를 고정해 두면 스크롤 보정이 흔들리지 않는다. */}
        {isLoadingOlderMessages ? (
          <div className="text-ink-faint py-1 text-center text-[12px]">
            이전 메시지를 불러오는 중…
          </div>
        ) : null}
        {visibleMessages.map((message, index) =>
          message.role === 'user' ? (
            <div key={message.id} className="flex justify-end">
              <div className="border-brand max-w-[85%] border-r-2 pr-3.5 text-right text-[14px] leading-[1.6] text-[#27272a]">
                <div className="text-ink-faint mb-0.5 text-[11px] uppercase tracking-[0.3px]">
                  You
                </div>
                {message.content}
              </div>
            </div>
          ) : (
            <ChatMessageCard
              key={message.id}
              message={message}
              onFeedback={onFeedback}
              onFollowUp={onFollowUp}
              onRetry={onRetry}
              // 다시 시도는 마지막 답변에만 의미가 있다(regenerate가 마지막 턴을 다시 만든다).
              canRetry={Boolean(onRetry) && !isBusy && index === lastIndex}
              animate={isBusy && index === lastIndex}
            />
          )
        )}
        {showPending ? <PendingIndicator /> : null}
      </div>
    </div>
  )
}
