'use client'

import { useCallback, useEffect, useRef, useState } from 'react'

import { useChat } from '@ai-sdk/react'
import { DefaultChatTransport } from 'ai'
import { FileText, MessageSquareText, Trash2 } from 'lucide-react'
import { toast } from 'sonner'

import { AdminChatAuthError, adminChatFetch } from '@/auth/admin-chat-fetch'
import { ChatApiError, useAdminConversation } from '@/chat-admin/hooks/use-admin-conversation'
import {
  useConversationFiles,
  type ConversationFileScope,
} from '@/chat-admin/hooks/use-conversation-files'
import { groupSourcesByDocument } from '@/chat-admin/lib/group-sources'
import { formatDateTime, formatHistoryTimestamp } from '@/shared/utils/format-date'

import { ChatExportDialog } from './chat-export-dialog'
import { ChatHistoryPanel } from './chat-history-panel'
import { ChatInputBar } from './chat-input-bar'
import { ChatThreadView } from './chat-thread-view'
import { SessionInfoPanel } from './session-info-panel'

import type {
  ChatMessage,
  ChatSource,
  ConversationType,
  FeedbackRating,
  HistoryGroup,
  RichResponse,
  SessionQueryType,
} from '../types'

/** chat-api SourceInfo 중 렌더에 필요한 필드만. document_id는 문서 그룹핑 키다. */
type SpikeSource = {
  document_id?: string
  document_title?: string
  page_number?: number | null
  source_url?: string | null
  highlighted_content?: string | null
  similarity_score?: number
}

type MessagePart = { type: string; text?: string; data?: unknown }

/** useChat setMessages가 받는 UIMessage[] 타입(과거 이력 시드용 캐스팅 대상). */
type SetMessagesArg = Parameters<ReturnType<typeof useChat>['setMessages']>[0]

function collectDataPart<T>(parts: MessagePart[], type: string): T | null {
  const matched = parts.filter((part) => part.type === type)
  if (matched.length === 0) return null
  return (matched[matched.length - 1].data as T) ?? null
}

/** useChat 메시지(parts)를 디자인 컴포넌트가 쓰는 ChatMessage[]로 변환한다. */
function toDesignMessages(
  messages: ReturnType<typeof useChat>['messages'],
  isBusy: boolean
): ChatMessage[] {
  return messages.map((message) => {
    const parts = message.parts as MessagePart[]
    const text = parts
      .filter((part) => part.type === 'text')
      .map((part) => part.text ?? '')
      .join('')

    if (message.role === 'user') {
      return { id: message.id, role: 'user', content: text }
    }

    const rawSources = collectDataPart<SpikeSource[]>(parts, 'data-sources') ?? []
    // 청크 단위로 오는 것을 문서 단위로 합친다 — 같은 파일·같은 페이지가 여러 번 뜨던 문제.
    const sources: ChatSource[] = groupSourcesByDocument(rawSources)

    // 스트리밍 응답은 metadata의 message_id를, 이력 복원은 message.id(=DB id)를 쓴다.
    const backendMessageId = collectDataPart<string>(parts, 'data-message-id') ?? message.id
    const followUps = collectDataPart<string[]>(parts, 'data-follow-up') ?? []
    const richResponse = collectDataPart<RichResponse>(parts, 'data-rich-response')
    const status = collectDataPart<string>(parts, 'data-status')

    return {
      id: message.id,
      role: 'assistant',
      messageId: backendMessageId,
      // rich 블록이 와도 본문은 그대로 둔다 — 블록은 본문 아래에 덧붙는다.
      // 첫 토큰이 오기 전에는 빈 문자열로 둔다. 예전에는 '…'를 채웠는데, 그러면
      // 답변 카드가 "…"라는 본문으로 완성된 것처럼 보이고 피드백 버튼까지 붙었다.
      // 대기 표시는 ChatThreadView 의 PendingIndicator 가 맡는다.
      sections: [{ text }],
      sources,
      rawSources,
      followUps,
      richResponse,
      status,
    }
  })
}

/**
 * AdminChatAuthError는 두 상황에서 온다. 토큰이 아직 없는 것은 화면이 인증보다 먼저 뜬
 * 경우라 잠시 뒤 되는 일이 많다. 갱신 실패 중 세션이 끝난 경우는 이미 로그인 화면으로
 * 이동하므로, 여기까지 남는 것은 5xx·네트워크 오류다. 만료라고 알리면 안 된다.
 *
 * 그 외에는 훅이 상태코드별로 만든 메시지를 그대로 쓴다 — 404는 "대화를 찾을 수 없습니다"
 * 하나로 통일되어 있어 403 분기가 없다.
 */
function errorMessage(error: unknown, fallback: string): string {
  if (error instanceof AdminChatAuthError) {
    return error.reason === 'refresh-failed'
      ? '관리자 채팅 인증을 갱신하지 못했습니다. 잠시 후 다시 시도해 주세요.'
      : '관리자 채팅을 준비하는 중입니다. 잠시 후 다시 시도해 주세요.'
  }
  if (error instanceof Error && error.message) return error.message
  return fallback
}

function toConversationType(sessionType?: string): ConversationType {
  return sessionType === 'DOCUMENT' ? '문서 기반 질의' : '일반 질의'
}

type PanelProps = {
  resetSignal?: number
  queryType?: SessionQueryType
  /**
   * 현재 대화의 실제 세션 유형을 페이지 헤더에 올려준다.
   * 이력에서 과거 대화를 고르면 헤더 버튼으로 고른 값(queryType)과 달라질 수 있어,
   * 표시 기준은 항상 이 값(= 활성 대화의 session_type)이다.
   */
  onActiveSessionTypeChange?: (sessionType: SessionQueryType) => void
}

/**
 * 관리자 전용 채팅 패널. Vercel AI SDK(useChat) 스트리밍을 BFF(/api/chat)에 연결하고,
 * 응답을 화면 컴포넌트가 쓰는 ChatMessage 타입으로 어댑트한다.
 * 모든 요청은 adminChatFetch를 거쳐 관리자 토큰을 싣는다.
 */
/** 진행 없는 스트림을 끊는 클라이언트 상한. rag-worker 의 LLM 호출 상한(120초)보다 짧게 잡는다. */
const STREAM_STALL_TIMEOUT_MS = 90_000

export function AdminChatPanel({
  resetSignal = 0,
  queryType = 'CONVERSATION',
  onActiveSessionTypeChange,
}: PanelProps) {
  const {
    conversations,
    conversationsError,
    activeConversation: activeConversationDetail,
    activeConversationId,
    selectConversation,
    startNewConversation,
    createConversation,
    refreshConversations,
    registerCreatedConversation,
    renameConversation,
    deleteConversation,
    loadMessages,
  } = useAdminConversation()

  const {
    files: conversationFiles,
    filesError,
    isUploading,
    activeJob,
    deleteFile,
    uploadFiles,
  } = useConversationFiles(activeConversationId)

  const [input, setInput] = useState('')
  const [exportOpen, setExportOpen] = useState(false)
  // 방금 고른 파일 이름. 첨부 목록(서버)은 인제스트가 끝나야 채워지므로
  // "준비 중" 화면에서 보여줄 이름은 업로드 시작 시점에 직접 들고 있는다.
  const [preparingFileNames, setPreparingFileNames] = useState<string[]>([])
  const conversationIdRef = useRef<string | null>(activeConversationId)
  const seededConversationRef = useRef<string | null>(null)
  // 위로 스크롤해 불러온 과거 메시지 페이징 상태. 지금까지 읽은 마지막 페이지와
  // 더 읽을 게 남았는지를 들고 있는다(서버 has_next 기준).
  const historyPageRef = useRef(1)
  const isLoadingOlderRef = useRef(false)
  const hasOlderRef = useRef(false)
  const [hasOlderMessages, setHasOlderMessages] = useState(false)
  const [isLoadingOlder, setIsLoadingOlder] = useState(false)
  // prepareSendMessagesRequest는 transport 생성 시점 클로저라 최신 세션 유형을 ref로 읽는다.
  const queryTypeRef = useRef<SessionQueryType>(queryType)

  const [transport] = useState(
    () =>
      new DefaultChatTransport({
        api: '/api/chat',
        // 스트리밍 요청도 관리자 토큰으로 나가야 한다. 401 재시도(Refresh 후 1회)는
        // adminChatFetch가 담당하고, 헤더는 매 요청 시점의 저장소 값을 읽는다.
        fetch: adminChatFetch,
        prepareSendMessagesRequest: ({ id, messages, trigger, messageId }) => {
          const conversationId = conversationIdRef.current
          return {
            body: {
              id,
              messages,
              trigger,
              messageId,
              ...(conversationId ? { conversationId } : { session_type: queryTypeRef.current }),
            },
          }
        },
      })
  )

  const { messages, sendMessage, setMessages, status, regenerate, stop } = useChat({
    transport,
    // 토큰마다 리렌더하면 마크다운 전체 재파싱이 겹쳐 느려진다. ~20fps로 묶는다.
    experimental_throttle: 50,
    onError: (error) => {
      toast.error(errorMessage(error, '메시지 전송에 실패했습니다.'))
    },
    onData: (part) => {
      if (part.type === 'data-conversation-id' && typeof part.data === 'string') {
        seededConversationRef.current = part.data
        conversationIdRef.current = part.data
        registerCreatedConversation(part.data)
      }
    },
  })

  useEffect(() => {
    conversationIdRef.current = activeConversationId
  }, [activeConversationId])

  useEffect(() => {
    queryTypeRef.current = queryType
  }, [queryType])

  /** 대화가 바뀌면 페이징을 1페이지 상태로 되돌린다. */
  const resetHistoryPaging = useCallback((hasNext: boolean, page = 1) => {
    historyPageRef.current = page
    hasOlderRef.current = hasNext
    setHasOlderMessages(hasNext)
    isLoadingOlderRef.current = false
    setIsLoadingOlder(false)
  }, [])

  /**
   * 저장된 활성 대화ID가 이미 없는 대화를 가리키는 경우가 있다. 문서만 올리고 질문 없이
   * 나가면 그 세션을 지우는데(abandonPendingConversation) localStorage 값은 남기 때문이다.
   * 그 ID를 붙들고 404를 띄우지 않고, 조용히 버린 뒤 일반 대화로 시작한다.
   */
  const discardMissingConversation = useCallback(() => {
    seededConversationRef.current = null
    conversationIdRef.current = null
    startNewConversation()
    setMessages([])
    resetHistoryPaging(false)
  }, [resetHistoryPaging, setMessages, startNewConversation])

  useEffect(() => {
    if (!activeConversationId) return
    if (seededConversationRef.current === activeConversationId) return
    seededConversationRef.current = activeConversationId
    let cancelled = false
    loadMessages(activeConversationId, 1)
      .then((seed) => {
        if (cancelled) return
        setMessages(seed.messages as unknown as SetMessagesArg)
        resetHistoryPaging(seed.hasNext, seed.page)
      })
      .catch((error) => {
        if (cancelled) return
        if (error instanceof ChatApiError && error.status === 404) {
          discardMissingConversation()
          return
        }
        toast.error(errorMessage(error, '대화를 불러오지 못했습니다.'))
      })
    return () => {
      cancelled = true
    }
  }, [
    activeConversationId,
    discardMissingConversation,
    loadMessages,
    resetHistoryPaging,
    setMessages,
  ])

  // 대화 목록 조회 실패는 화면에 빈 목록으로만 보여 원인을 알 수 없으므로 한 번 알린다.
  useEffect(() => {
    if (conversationsError) {
      toast.error(errorMessage(conversationsError, '대화 목록 조회에 실패했습니다.'))
    }
  }, [conversationsError])

  useEffect(() => {
    if (!filesError) return
    // 대화가 이미 없으면 첨부도 없는 게 당연하다. 그 404는 알리지 않는다 —
    // 활성 대화ID를 버리는 쪽(discardMissingConversation)이 이미 처리한다.
    if (filesError instanceof ChatApiError && filesError.status === 404) return
    toast.error(errorMessage(filesError, '첨부 목록 조회에 실패했습니다.'))
  }, [filesError])

  const isBusy = status === 'submitted' || status === 'streaming'

  /**
   * "준비 중" 판정.
   *
   * 업로드 응답이 온 뒤(isUploading=false) 인제스트 작업 첫 폴링이 돌아오기 전(activeJob=null)
   * 까지 짧은 공백이 있다. 그 사이에 준비 중 표시가 꺼졌다 켜지면서 안내 문구가 깜빡이고
   * 보유하던 파일명도 날아갔다. 그래서 파일명 보유분 자체를 판정에 포함해 공백을 메운다.
   */
  const isPreparingFiles = isUploading || Boolean(activeJob) || preparingFileNames.length > 0

  // 인제스트가 끝나면(성공·실패 무관) 보유분을 비운다. 성공이면 아래 목록 효과가 먼저 비운다.
  const hadActiveJobRef = useRef(false)
  useEffect(() => {
    if (activeJob) {
      hadActiveJobRef.current = true
      return
    }
    if (hadActiveJobRef.current) {
      hadActiveJobRef.current = false
      setPreparingFileNames([])
    }
  }, [activeJob])

  // 서버 첨부 목록이 채워지면 그쪽이 이름을 대신한다.
  useEffect(() => {
    if (conversationFiles.length > 0) setPreparingFileNames([])
  }, [conversationFiles.length])

  const handleSend = () => {
    const text = input.trim()
    if (!text || isBusy || isInputBlocked) return
    // 문서 기반 질의는 첨부 시점에 대화가 먼저 만들어져(제목 없이) BFF의 제목 부여 경로를
    // 타지 않는다(app/api/chat/route.ts는 대화가 없을 때만 질문을 제목으로 쓴다).
    // 그래서 첫 질문으로 제목을 채운다 — 대민 챗봇의 submitDocumentQuery와 같은 처리다
    // (chat-sdk document-conversation-service.ts). 길이는 BFF와 맞춰 50자로 자른다.
    if (activeConversationId && messages.length === 0 && !activeConversation?.title) {
      void renameConversation(activeConversationId, text.slice(0, 50)).catch(() => undefined)
    }
    sendMessage({ text })
    setInput('')
  }

  /** 추천 질문 클릭 — 입력창을 거치지 않고 바로 전송한다. */
  const handleFollowUp = (question: string) => {
    if (isBusy) return
    sendMessage({ text: question })
  }

  /**
   * 다시 시도 — 마지막 답변을 버리고 같은 질문을 서버에 다시 보낸다.
   * AI SDK 표준 경로(regenerate)를 쓰기로 정해서 BFF는 손대지 않는다.
   * 스트림 재개(resume_stream) 방식을 골랐다면 BFF가 `event: stream`을 흘려보내야 했다.
   */
  const handleRetry = () => {
    if (isBusy) return
    regenerate()
  }

  /** 첨부 업로드. 파일 수·용량 한도와 소유권은 서버가 검사하므로 실패 사유를 그대로 노출한다. */
  /**
   * 첨부 때문에 만들어졌지만 아직 질의에 쓰이지 않은 DOCUMENT 대화.
   *
   * 문서만 올리고 질문 없이 벗어나면 "제목 없는 대화"가 이력에 남는다. 원래 생기면 안 되는
   * 세션이므로 이탈 시점에 지운다. 대민 챗봇도 질의 없이 벗어나면 정리한다
   * (chat-container.tsx의 언마운트 cleanup, abandonDocumentSession).
   * 질문을 한 번이라도 보내면 정식 대화가 되므로 대상에서 뺀다.
   */
  const abandonableConversationRef = useRef<string | null>(null)

  const abandonPendingConversation = useCallback(
    (options?: { keepalive?: boolean }) => {
      const target = abandonableConversationRef.current
      if (!target) return
      abandonableConversationRef.current = null
      // 언로드 경로에서는 응답을 기다릴 수 없어 keepalive로 보낸다(best-effort).
      // 실패해도 사용자에게 알릴 일이 아니라 조용히 넘긴다.
      void adminChatFetch(`/api/chat/conversations/${target}`, {
        method: 'DELETE',
        keepalive: options?.keepalive,
      })
        .then(() => refreshConversations())
        .catch(() => undefined)
    },
    [refreshConversations]
  )

  const handleAttach = async (picked: File[], accessScope: ConversationFileScope) => {
    try {
      // 문서 기반 질의는 "문서 먼저, 질문 나중"이라 첨부 시점에 대화가 없을 수 있다.
      // 대민 챗봇처럼 파일을 고른 순간 DOCUMENT 대화를 만든다(apps/chatbot chat/page.tsx).
      // 버튼을 누르자마자 만들지 않는 이유는 빈 대화가 이력에 쌓이지 않게 하기 위해서다.
      setPreparingFileNames(picked.map((file) => file.name))
      let conversationId = activeConversationId
      if (!conversationId) {
        conversationId = await createConversation('DOCUMENT')
        // 질의 없이 벗어나면 지울 대상으로 표시한다.
        abandonableConversationRef.current = conversationId
      }
      await uploadFiles(picked, accessScope, conversationId)
    } catch (error) {
      setPreparingFileNames([])
      toast.error(errorMessage(error, '첨부 업로드에 실패했습니다.'))
    }
  }

  /**
   * 질의 전(아직 이 문서로 질문하지 않은 상태)에만 삭제할 수 있다.
   * 대민 챗봇도 전송 전 엔트리만 removeFile로 지운다(chat-prompt-input.tsx).
   * 질의 후에는 헤더의 건수 표시만 남는다.
   */
  const handleDeleteFile = async (documentId: string) => {
    try {
      await deleteFile(documentId)
    } catch (error) {
      toast.error(errorMessage(error, '첨부 삭제에 실패했습니다.'))
    }
  }

  const handleSelect = async (id: string) => {
    if (id === activeConversationId || isBusy) return
    abandonPendingConversation()
    seededConversationRef.current = id
    conversationIdRef.current = id
    try {
      const seed = await selectConversation(id)
      setMessages(seed.messages as unknown as SetMessagesArg)
      resetHistoryPaging(seed.hasNext, seed.page)
    } catch (error) {
      toast.error(errorMessage(error, '대화를 불러오지 못했습니다.'))
    }
  }

  const handleNewConversation = () => {
    if (isBusy) return
    // 문서만 올려두고 질문 없이 새 대화로 넘어가면 그 세션은 남기지 않는다.
    abandonPendingConversation()
    startNewConversation()
    seededConversationRef.current = null
    conversationIdRef.current = null
    setPreparingFileNames([])
    setMessages([])
    resetHistoryPaging(false)
  }

  /**
   * 위로 스크롤해 더 오래된 메시지를 이어 붙인다.
   *
   * chat-api는 최신순 페이징이라 page+1이 더 과거 구간이다. 받은 페이지를 화면 순서로
   * 뒤집은 뒤(훅의 mapMessagesToUIMessages) 현재 목록 **앞에** 붙인다. 스크롤 위치
   * 보정은 ChatThreadView가 한다.
   */
  const handleLoadOlderMessages = useCallback(async () => {
    const conversationId = conversationIdRef.current
    if (!conversationId || !hasOlderRef.current || isLoadingOlderRef.current) return
    isLoadingOlderRef.current = true
    setIsLoadingOlder(true)
    const nextPage = historyPageRef.current + 1
    try {
      const older = await loadMessages(conversationId, nextPage)
      // 불러오는 사이 대화를 바꿨으면 남의 대화에 붙이지 않는다.
      if (conversationIdRef.current !== conversationId) return
      historyPageRef.current = older.page
      hasOlderRef.current = older.hasNext
      setHasOlderMessages(older.hasNext)
      if (older.messages.length > 0) {
        setMessages(((prev: unknown[]) => [
          ...older.messages,
          ...prev,
        ]) as unknown as SetMessagesArg)
      }
    } catch (error) {
      if (error instanceof ChatApiError && error.status === 404) {
        discardMissingConversation()
        return
      }
      toast.error(errorMessage(error, '이전 메시지를 불러오지 못했습니다.'))
    } finally {
      isLoadingOlderRef.current = false
      setIsLoadingOlder(false)
    }
  }, [discardMissingConversation, loadMessages, setMessages])

  const handleFeedback = async (messageId: string, rating: FeedbackRating) => {
    try {
      await adminChatFetch('/api/chat/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message_id: messageId, rating }),
      })
    } catch (error) {
      toast.error(errorMessage(error, '피드백 전송에 실패했습니다.'))
    }
  }

  const handleRename = async (id: string, title: string) => {
    try {
      await renameConversation(id, title)
    } catch (error) {
      // 목록은 서버 상태를 유지한다(낙관적 갱신 미적용).
      toast.error(errorMessage(error, '대화 제목 수정에 실패했습니다.'))
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await deleteConversation(id)
      if (id === activeConversationId) {
        seededConversationRef.current = null
        conversationIdRef.current = null
        setMessages([])
        resetHistoryPaging(false)
      }
    } catch (error) {
      // 목록은 서버 상태를 유지한다.
      toast.error(errorMessage(error, '대화 삭제에 실패했습니다.'))
    }
  }

  // 페이지 헤더의 "새 대화" 버튼이 눌리면 signal이 증가해 새 대화를 시작한다.
  // 질의가 한 번이라도 오가면 정식 대화다. 정리 대상에서 뺀다.
  useEffect(() => {
    if (messages.length > 0) abandonableConversationRef.current = null
  }, [messages.length])

  // 화면을 벗어나거나 탭을 닫을 때 질의 없이 만들어진 대화를 지운다.
  //
  // 이벤트는 beforeunload 가 아니라 pagehide 를 쓴다. beforeunload 는 탭 닫기·bfcache
  // 경로에서 건너뛰는 경우가 있어 세션이 그대로 남는다(실제로 정리되지 않은 세션이 쌓였다).
  // 대민 챗봇도 같은 이유로 pagehide + keepalive 조합을 쓴다(apps/chatbot chat/page.tsx).
  useEffect(() => {
    const onPageHide = () => abandonPendingConversation({ keepalive: true })
    window.addEventListener('pagehide', onPageHide)
    return () => {
      window.removeEventListener('pagehide', onPageHide)
      abandonPendingConversation()
    }
  }, [abandonPendingConversation])

  useEffect(() => {
    if (resetSignal > 0) handleNewConversation()
    // handleNewConversation은 매 렌더 최신값이 캡처되므로 signal에만 의존한다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resetSignal])

  const designMessages = toDesignMessages(messages, isBusy)

  // 진행이 멈춘 스트림을 끊는다. chat-api 는 300초까지 기다리지만(stream_timeout_sec),
  // rag-worker 의 LLM 호출 상한이 120초라 그 안에 아무 토큰도 안 오면 사실상 실패다.
  // 타이머는 토큰이 올 때마다 다시 걸리므로, 긴 답변이 천천히 오는 것은 끊지 않는다.
  const streamedLength =
    designMessages[designMessages.length - 1]?.sections?.map((section) => section.text).join('')
      .length ?? 0
  useEffect(() => {
    if (!isBusy) return
    const timer = setTimeout(() => {
      stop()
      toast.error('응답이 지연되어 중단했습니다. 잠시 후 다시 시도해 주세요.')
    }, STREAM_STALL_TIMEOUT_MS)
    return () => clearTimeout(timer)
  }, [isBusy, streamedLength, stop])
  // 단건 조회가 최신이지만, 도착 전에는 목록의 요약을 쓴다.
  const activeConversation =
    activeConversationDetail ?? conversations.find((c) => c.id === activeConversationId)
  // 제목이 비어 있어도 대화 자체는 있을 수 있다(첨부만 하고 질문 없이 남은 세션 등).
  // 그때는 이력 목록과 같은 '제목 없는 대화'로 부른다. '새 대화'는 활성 대화가 아예 없을 때만이다.
  const title = activeConversation?.title || (activeConversationId ? '제목 없는 대화' : '새 대화')

  // 활성 대화가 있으면 그 세션 유형을, 없으면(새 대화 예정) 헤더 버튼으로 고른 값을 따른다.
  const activeSessionType: SessionQueryType =
    activeConversation?.session_type === 'DOCUMENT'
      ? 'DOCUMENT'
      : activeConversation?.session_type === 'CONVERSATION'
        ? 'CONVERSATION'
        : queryType
  const isDocumentSession = activeSessionType === 'DOCUMENT'

  /**
   * 문서 기반 질의는 문서가 준비돼야 질문할 수 있다.
   * 대민 챗봇도 같은 규칙이다 — "파일 업로드가 완료되어야 텍스트 입력 및 submit 활성화"
   * (apps/chatbot chat/page.tsx 의 isInputDisabled).
   * 이미 오간 메시지가 있으면 첨부는 끝난 대화이므로 막지 않는다.
   */
  const needsDocumentUpload =
    isDocumentSession && messages.length === 0 && conversationFiles.length === 0
  const isInputBlocked = isPreparingFiles || needsDocumentUpload
  const inputPlaceholder = isPreparingFiles
    ? '잠시만 기다려 주세요. 문서 업로드중입니다.'
    : needsDocumentUpload
      ? '문서를 먼저 업로드해 주세요.'
      : '질문을 입력하세요. Shift+Enter로 줄바꿈'
  const HeaderIcon = isDocumentSession ? FileText : MessageSquareText

  // 페이지 헤더가 현재 질의 유형을 표시할 수 있도록 확정된 값을 올려보낸다.
  useEffect(() => {
    onActiveSessionTypeChange?.(activeSessionType)
  }, [activeSessionType, onActiveSessionTypeChange])

  const historyGroups: HistoryGroup[] = [
    {
      label: '대화',
      items: conversations.map((conversation) => ({
        id: conversation.id,
        conversationId: conversation.id,
        title: conversation.title || '제목 없는 대화',
        // 마지막 활동 기준. 아직 갱신된 적 없으면 생성 시각을 쓴다.
        time: formatHistoryTimestamp(conversation.updated_at ?? conversation.created_at),
        icon: conversation.session_type === 'DOCUMENT' ? 'file' : 'chat',
      })),
    },
  ]

  return (
    <div className="flex min-h-0 flex-1 gap-4">
      <div className="border-hairline bg-surface flex min-w-0 flex-1 flex-col overflow-hidden rounded-[10px] border">
        <div className="border-hairline flex items-center justify-between gap-3 border-b px-[18px] py-[11px]">
          <div className="flex min-w-0 items-center gap-2">
            <HeaderIcon className="text-ink-faint h-[15px] w-[15px] shrink-0" strokeWidth={1.7} />
            <span className="text-ink truncate text-[14px] font-medium -tracking-[0.2px]">
              {title}
            </span>
            {/* 질의 후에는 첨부를 삭제할 수 없으므로 목록 대신 건수만 알린다.
                질의 전에는 입력바에 칩+삭제 버튼이 그대로 보인다. */}
            {messages.length > 0 && conversationFiles.length > 0 ? (
              <span className="text-ink-faint shrink-0 text-[12px]">
                - {conversationFiles.length}건의 문서가 업로드됨
              </span>
            ) : null}
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              title="대화 삭제"
              disabled={!activeConversationId || isBusy}
              onClick={() => {
                if (activeConversationId && window.confirm('이 대화를 삭제하시겠습니까?')) {
                  handleDelete(activeConversationId)
                }
              }}
              className="bg-surface hover:bg-danger-bg flex h-[26px] w-[26px] items-center justify-center rounded-md border border-[#f1d5d5] transition-colors disabled:opacity-40"
            >
              <Trash2 className="text-danger h-[13px] w-[13px]" strokeWidth={1.7} />
            </button>
          </div>
        </div>

        {/* relative: 음성 입력 표시(ChatVoiceIndicator)를 이 영역 가운데에 놓는 기준이다. */}
        <div className="relative flex min-h-0 flex-1 flex-col overflow-hidden">
          <ChatThreadView
            messages={designMessages}
            isBusy={isBusy}
            hasOlderMessages={hasOlderMessages}
            isLoadingOlderMessages={isLoadingOlder}
            onLoadOlderMessages={handleLoadOlderMessages}
            onFeedback={handleFeedback}
            onFollowUp={handleFollowUp}
            onRetry={handleRetry}
            isDocumentSession={isDocumentSession}
            attachedFileCount={conversationFiles.length}
            // 업로드 전송 중이거나 인제스트 작업이 아직 도는 동안은 "준비 중"으로 알린다.
            isPreparingFiles={isPreparingFiles}
            preparingFileNames={preparingFileNames}
          />
          <ChatInputBar
            value={input}
            onChange={setInput}
            onSend={handleSend}
            // 질의를 보내고 나면 빈 배열을 줘서 칩과 삭제 버튼이 사라진다(업로드분은 삭제 불가).
            files={messages.length === 0 ? conversationFiles : []}
            onAttach={handleAttach}
            onDeleteFile={handleDeleteFile}
            // chat-api는 DOCUMENT 세션에만 첨부를 허용한다(그 외 400).
            // 일반 질의에서는 쓸 일이 없는 버튼이라 잠그지 않고 아예 감춘다.
            // 대민 챗봇도 문서 모드에서만 첨부 UI를 띄운다(apps/chatbot chat/page.tsx의 type 분기).
            attachHidden={!isDocumentSession}
            isUploading={isUploading}
            inputDisabled={isInputBlocked}
            placeholder={inputPlaceholder}
          />
        </div>
      </div>

      <div className="flex w-[328px] shrink-0 flex-col gap-3 overflow-hidden">
        <ChatHistoryPanel
          groups={historyGroups}
          countLabel={`${conversations.length}개`}
          activeConversationId={activeConversationId ?? ''}
          onSelect={handleSelect}
          onRename={handleRename}
          onDelete={handleDelete}
        />
        <SessionInfoPanel
          session={{
            userId: activeConversation?.admin_id || '-',
            sessionId: activeConversationId ?? '-',
            startedAt: formatDateTime(activeConversation?.created_at),
            conversationType: toConversationType(activeSessionType),
          }}
          // 헤더에 있던 다운로드 버튼을 없애고 이 버튼 하나로 모았다.
          // 포맷 선택은 다이얼로그가 하므로 동작은 기존 헤더 버튼과 같다.
          onExport={() => setExportOpen(true)}
          exportDisabled={!activeConversationId}
        />
      </div>

      <ChatExportDialog
        conversationId={activeConversationId}
        conversationTitle={title}
        open={exportOpen}
        onOpenChange={setExportOpen}
      />
    </div>
  )
}
