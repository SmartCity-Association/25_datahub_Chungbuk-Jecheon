'use client'

import { useEffect } from 'react'

import Link from 'next/link'
import { useSearchParams } from 'next/navigation'

import { useDocumentsList } from '@/documents/hooks/use-documents'
import { accessScopeLabel } from '@/documents/lib/access-scope'
import { documentViewPolicy, getDocumentKind } from '@/documents/lib/document-kind'
import { DocStatusPill } from '@/shared/components/admin/status-pill'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/shared/components/ui/table'
import { usePagination } from '@/shared/hooks/use-pagination'
import { formatDateTime } from '@/shared/utils/format-date'

export function DocsTable() {
  const searchParams = useSearchParams()
  const q = searchParams.get('q') || ''
  // 서버 계약(백엔드 작업 5): access_scope=open|close, is_conversation=true|false
  const accessScope = searchParams.get('access_scope') || ''
  const isConversation = searchParams.get('is_conversation') || ''
  // 대화 첨부 문서 묶어 보기. UUID를 손으로 치는 필터는 만들지 않기로 했고(결정 7),
  // 문서 상세의 "대화 ID" 링크가 이 파라미터를 채워 준다.
  const conversationId = searchParams.get('conversation_id') || ''
  // 구분 필터. 서버 파라미터는 `filter`, 값은 rag|nl2sql 이다(계약 §1.2).
  const kindFilter = searchParams.get('filter') || ''

  const { page, setPage, paginationParams } = usePagination()

  // When search query or filters change, reset to page 1
  useEffect(() => {
    setPage(1)
  }, [q, accessScope, isConversation, conversationId, kindFilter, setPage])

  const { data, isLoading, isError } = useDocumentsList({
    ...paginationParams,
    q: q || undefined,
    access_scope: accessScope || undefined,
    is_conversation: isConversation || undefined,
    conversation_id: conversationId || undefined,
    filter: kindFilter || undefined,
  })

  if (isLoading) {
    return <div className="text-ink-muted p-10 text-center">데이터를 불러오는 중입니다...</div>
  }

  if (isError) {
    return <div className="p-10 text-center text-red-500">데이터를 불러오는데 실패했습니다.</div>
  }

  const documents: any[] = (data as any)?.documents || []
  const total: number = (data as any)?.total || 0
  const totalPages = Math.ceil(total / paginationParams.page_size)

  return (
    <div className="bg-surface flex min-h-0 flex-1 flex-col">
      <div className="flex-1 overflow-auto">
        {/* 카드 내부 가로 여백 20px. 공용 Table 기본값은 14px 이지만 감사 로그·사용자
            관리 테이블이 px-5 라서 문서 관리만 좁아 보였다. 툴바·배너·페이저도 같은 값이다. */}
        <Table className="[&_td]:px-5 [&_th]:whitespace-nowrap [&_th]:px-5">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>제목</TableHead>
              {/* '유형'(csv/pdf) 컬럼 삭제 — 아래 문서유형 칩과 정보가 겹친다(2026-09-11). */}
              <TableHead className="w-[132px]">문서유형(출처)</TableHead>
              <TableHead className="w-[70px] text-right">청크</TableHead>
              <TableHead className="w-[90px]">공개 범위</TableHead>
              {/* 문서 구분(일반/대화 첨부) 컬럼 삭제 — 관리자 채팅 업로드는 임시 파일이라
                  목록 쿼리가 chat_upload 를 기본 제외한다. 남는 행은 전부 '일반'이었다. */}
              {/* 부서(작성자) 컬럼 삭제 — 등록 화면에서 부서 입력을 없앴고, 워커는 오버라이드가
                  없으면 파서가 문서에서 뽑은 값을 그대로 남긴다. 목록에 파서 부산물이 뜨는 것을
                  막는다. department는 검색·필터·KPI 어디에도 쓰이지 않아 기능 손실이 없다. */}
              <TableHead className="w-[178px]">수정일</TableHead>
              <TableHead className="w-[104px]">상태</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {documents.length === 0 && (
              <TableRow>
                <TableCell colSpan={6} className="text-ink-muted py-10 text-center">
                  {q || accessScope || isConversation || conversationId || kindFilter
                    ? '조건에 맞는 문서가 없습니다.'
                    : '등록된 문서가 없습니다.'}
                </TableCell>
              </TableRow>
            )}
            {documents.map((d) => {
              const kind = getDocumentKind(d)
              const policy = documentViewPolicy(kind)
              return (
                <TableRow key={d.document_id}>
                  <TableCell className="font-medium">
                    <Link
                      href={`/docs/${d.document_id}`}
                      className="hover:text-brand-text transition-colors"
                    >
                      {d.document_title}
                    </Link>
                  </TableCell>
                  <TableCell>
                    {/* 칩 규격은 status-pill.tsx 와 같다. RAG 행이 '-' 로 비지 않게 정책 라벨을 쓴다. */}
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none ${
                        policy.highlightKindChip
                          ? 'bg-brand-soft border-brand-200 text-brand-text'
                          : 'bg-surface-muted border-hairline text-ink-muted'
                      }`}
                    >
                      {policy.kindLabel}
                    </span>
                  </TableCell>
                  <TableCell className="tabular text-ink-muted text-right text-[12.5px]">
                    {/* NL2SQL·데이터마트는 청킹을 타지 않아 항상 0 이다. 0 대신 비운다. */}
                    {policy.showChunkCount ? d.chunk_count : '—'}
                  </TableCell>
                  <TableCell className="text-ink-muted text-[12.5px]">
                    {accessScopeLabel(d.access_scope)}
                  </TableCell>
                  <TableCell className="tabular text-ink-faint whitespace-nowrap text-[12px]">
                    {formatDateTime(d.updated_at)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    <DocStatusPill status={d.status} />
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>

      {/* pager */}
      {totalPages > 1 && (
        <div className="border-hairline bg-surface text-ink-muted flex shrink-0 items-center justify-center border-t px-5 py-3 text-[12px]">
          <div className="flex items-center gap-1">
            {Array.from({ length: totalPages }, (_, i) => i + 1).map((p) => (
              <button
                key={p}
                onClick={() => setPage(p)}
                className={`tabular h-[26px] min-w-[26px] rounded-[5px] text-[12px] transition-colors ${
                  p === page
                    ? 'bg-brand-soft text-brand-text font-semibold'
                    : 'text-ink-muted hover:bg-surface-muted'
                }`}
              >
                {p}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
