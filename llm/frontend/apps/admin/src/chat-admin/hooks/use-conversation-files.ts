'use client'

import { useCallback, useState } from 'react'

import { useQuery, useQueryClient } from '@tanstack/react-query'

import { adminChatFetch } from '@/auth/admin-chat-fetch'
import { ChatApiError } from '@/chat-admin/hooks/use-admin-conversation'

/** 서버 한도(chat_upload_max_files)와 같은 값. 초과분은 서버가 400으로 막는다. */
export const CONVERSATION_FILE_MAX = 5

const JOB_POLL_INTERVAL_MS = 3000
const JOB_TERMINAL_STATUSES = new Set(['completed', 'failed', 'SUCCESS', 'FAILURE'])

/** 관리자 첨부는 open|close를 고를 수 있고, 익명 사용자는 서버가 open으로 강제한다. */
export type ConversationFileScope = 'open' | 'close'

export type ConversationFile = {
  document_id: string
  filename: string
  status?: string | null
  access_scope?: ConversationFileScope
  is_conversation?: boolean
  conversation_id?: string
}

type ConversationFileListResponse = {
  files?: ConversationFile[]
  total?: number
}

type ConversationFileJob = {
  job_id: string
  status: string
  progress?: number | null
  message?: string | null
  error?: string | null
}

function filesQueryKey(conversationId: string | null) {
  return ['admin-chat', 'conversation-files', conversationId] as const
}

async function readError(res: Response, fallback: string): Promise<ChatApiError> {
  if (res.status === 404) return new ChatApiError(res.status, '대화를 찾을 수 없습니다.')
  const body = (await res.json().catch(() => null)) as { error?: string; detail?: string } | null
  return new ChatApiError(res.status, body?.error || body?.detail || fallback)
}

/**
 * 대화 첨부 문서 업로드/목록/삭제 + 인제스트 작업 폴링.
 *
 * 서버가 파일 수·용량 한도와 대화 소유권을 검사하므로 여기서는 최소 가드만 둔다.
 * 공개 범위는 업로드 시점에 파일 묶음 단위로 지정한다(백엔드 작업 3·5 계약).
 */
export function useConversationFiles(conversationId: string | null) {
  const queryClient = useQueryClient()
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const [isUploading, setIsUploading] = useState(false)

  const filesQuery = useQuery({
    queryKey: filesQueryKey(conversationId),
    enabled: Boolean(conversationId),
    // 이미 지워진 대화를 가리키면 다시 물어도 404다.
    retry: (failureCount, error) =>
      error instanceof ChatApiError && error.status >= 400 && error.status < 500
        ? false
        : failureCount < 2,
    queryFn: async (): Promise<ConversationFile[]> => {
      if (!conversationId) return []
      const res = await adminChatFetch(`/api/chat/conversations/${conversationId}/files`)
      if (!res.ok) throw await readError(res, '첨부 목록 조회에 실패했습니다.')
      const data = (await res.json()) as ConversationFileListResponse
      return data.files ?? []
    },
  })

  // 업로드 작업은 종료 상태가 될 때까지만 폴링하고, 끝나면 목록을 갱신한다.
  const jobQuery = useQuery({
    queryKey: ['admin-chat', 'conversation-file-job', conversationId, activeJobId],
    enabled: Boolean(conversationId && activeJobId),
    refetchInterval: (query) => {
      const status = (query.state.data as ConversationFileJob | undefined)?.status
      return status && JOB_TERMINAL_STATUSES.has(status) ? false : JOB_POLL_INTERVAL_MS
    },
    queryFn: async (): Promise<ConversationFileJob | null> => {
      if (!conversationId || !activeJobId) return null
      const res = await adminChatFetch(
        `/api/chat/conversations/${conversationId}/files/jobs/${activeJobId}`
      )
      if (!res.ok) throw await readError(res, '첨부 처리 상태 조회에 실패했습니다.')
      const job = (await res.json()) as ConversationFileJob
      if (JOB_TERMINAL_STATUSES.has(job.status)) {
        setActiveJobId(null)
        await queryClient.invalidateQueries({ queryKey: filesQueryKey(conversationId) })
      }
      return job
    },
  })

  const uploadFiles = useCallback(
    async (
      files: File[],
      accessScope: ConversationFileScope = 'close',
      // 첨부 시점에 대화를 막 만든 경우 훅의 conversationId는 아직 이전 값이다.
      // 호출부가 방금 만든 ID를 넘기면 그것을 우선한다.
      overrideConversationId?: string
    ) => {
      const targetId = overrideConversationId ?? conversationId
      if (!targetId || files.length === 0) return
      const form = new FormData()
      files.forEach((file) => form.append('files', file))
      // 서버 기본값도 close지만 화면에서 고른 값을 항상 명시한다(잘못된 값은 422).
      form.append('access_scope', accessScope)

      setIsUploading(true)
      try {
        const res = await adminChatFetch(`/api/chat/conversations/${targetId}/files`, {
          method: 'POST',
          body: form,
        })
        if (!res.ok) throw await readError(res, '첨부 업로드에 실패했습니다.')
        const data = (await res.json()) as { job_id?: string }
        if (data.job_id) setActiveJobId(data.job_id)
        await queryClient.invalidateQueries({ queryKey: filesQueryKey(targetId) })
      } finally {
        setIsUploading(false)
      }
    },
    [conversationId, queryClient]
  )

  /**
   * 첨부 삭제. 서버는 202로 접수만 하고 실제 삭제는 비동기라(dispatch_delete_conversation_file)
   * 바로 목록을 다시 불러도 그 파일이 남아 있다. 그래서 캐시에서 먼저 지우고(낙관적 갱신)
   * 실패하면 되돌린다. 대민 챗봇도 로컬 상태에서 먼저 제거한다(chat-prompt-input.tsx removeFile).
   */
  const deleteFile = useCallback(
    async (documentId: string) => {
      if (!conversationId) return
      const key = filesQueryKey(conversationId)
      const previous = queryClient.getQueryData<ConversationFile[]>(key)
      queryClient.setQueryData<ConversationFile[]>(key, (current) =>
        (current ?? []).filter((file) => file.document_id !== documentId)
      )
      try {
        const res = await adminChatFetch(
          `/api/chat/conversations/${conversationId}/files/${documentId}`,
          { method: 'DELETE' }
        )
        if (!res.ok) throw await readError(res, '첨부 삭제에 실패했습니다.')
      } catch (error) {
        if (previous) queryClient.setQueryData(key, previous)
        throw error
      }
    },
    [conversationId, queryClient]
  )

  return {
    files: filesQuery.data ?? [],
    filesError: filesQuery.error as Error | null,
    isUploading,
    /** 인제스트 진행 중인 작업. 없으면 null. */
    activeJob: jobQuery.data ?? null,
    uploadFiles,
    deleteFile,
  }
}
