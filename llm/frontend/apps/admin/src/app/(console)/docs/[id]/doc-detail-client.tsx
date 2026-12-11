'use client'

import { useEffect, useState } from 'react'

import Link from 'next/link'

import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ChevronRight, Loader2, AlertTriangle } from 'lucide-react'
import { toast } from 'sonner'

import { useDocumentAction } from '@/documents/hooks/use-document-actions'
import { useDocumentDetail } from '@/documents/hooks/use-documents'
import { accessScopeLabel, toEditableAccessScope } from '@/documents/lib/access-scope'
import { accessScopeErrorMessage } from '@/documents/lib/access-scope-error'
import { documentViewPolicy, getDocumentKind } from '@/documents/lib/document-kind'
import { documentsService } from '@/documents/services'
import { COLUMN_LIST_MAX_LENGTH, type AccessScope } from '@/documents/types'
import { ACCESS_SCOPE_OPTIONS } from '@/enums/document-options-enum'
import { DetailActions } from '@/shared/components/docs/detail-actions'
import { DocumentChunksPanel } from '@/shared/components/docs/document-chunks-panel'
import { ProgressBanner } from '@/shared/components/docs/upload-progress-banner'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'
import { formatDateTime } from '@/shared/utils/format-date'

// 화면에 표시하는 상한이다. 여기서 입력을 막지는 않고 표시만 한다.
// 컬럼설명은 컬럼마다 한 줄씩 들어가므로 파일설명보다 상한이 높다.
const DESCRIPTION_MAX_LENGTH = 2000

function CharCount({ length, max }: { length: number; max: number }) {
  const isOver = length > max
  return (
    <span
      aria-live="polite"
      className={`self-end text-[11px] tabular-nums ${isOver ? 'text-danger' : 'text-ink-faint'}`}
    >
      {length.toLocaleString()} / {max.toLocaleString()}자
    </span>
  )
}

export default function DocDetailClient({ id }: { id: string }) {
  const { data: doc, isLoading, isError } = useDocumentDetail(id)
  const queryClient = useQueryClient()

  const [reindexNotice, setReindexNotice] = useState<{
    state: 'progress' | 'completed' | 'failed'
    message: string
  } | null>(null)

  const [title, setTitle] = useState('')
  const [accessScope, setAccessScope] = useState<AccessScope>('close')
  const [description, setDescription] = useState('')
  const [columnList, setColumnList] = useState('')

  useEffect(() => {
    if (doc) {
      setTitle(doc.document_title)
      setAccessScope(toEditableAccessScope(doc.access_scope))
      setDescription(doc.description ?? '')
      setColumnList(doc.column_list ?? '')
    }
  }, [doc])

  // 유형 판별과 화면 표시 정책은 document-kind 모듈 한 곳에서만 한다.
  const policy = documentViewPolicy(getDocumentKind(doc))

  const {
    mutate: reindexMutate,
    isPending: isReindexing,
    job: reindexJob,
  } = useDocumentAction('reindex')

  const handleReindex = () => {
    if (!window.confirm('문서를 재색인 하시겠습니까?')) return
    setReindexNotice({
      state: 'progress',
      message:
        '재색인 작업을 요청했습니다. 원본 문서를 다시 읽고 청크와 벡터 인덱스를 갱신하는 중입니다.',
    })
    if (!doc) return
    reindexMutate(doc.document_id, {
      onSuccess: () => {
        setReindexNotice({
          state: 'completed',
          message: '재색인이 완료되었습니다. 최신 청크와 검색 인덱스가 반영되었습니다.',
        })
      },
      onError: (err: Error) => {
        setReindexNotice({
          state: 'failed',
          message: `재색인 실패: ${err.message}`,
        })
      },
    })
  }

  const dismissReindexNotice = () => setReindexNotice(null)

  const updateMutation = useMutation({
    mutationFn: () =>
      documentsService.updateDocument(doc!.document_id, {
        document_title: title.trim(),
        // 데이터셋 전용 필드는 해당 유형일 때만 실어 보낸다. RAG 문서에 빈 값을 덮어쓰지 않는다.
        ...(policy.showDatasetFields
          ? { description: description.trim(), column_list: columnList.trim() }
          : {}),
      }),
    onSuccess: () => {
      // 성공 문구는 handleUpdate 가 한 번만 띄운다(제목·공개 범위를 같이 저장해도 토스트는 1개).
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['documents'] })
      }, 2000)
    },
    onError: (err: Error) => {
      toast.error(`수정 실패: ${err.message}`)
    },
  })

  /**
   * 공개 범위는 범용 PATCH가 아니라 전용 API로만 바꾼다(백엔드 작업 5).
   * 서버가 대화 첨부 문서·삭제 문서를 409로, Qdrant 동기화 실패를 503으로 거부한다.
   * 서버 detail을 그대로 띄우면 "청크가 0개라 반영할 대상이 없는" 경우까지 동기화 장애로
   * 읽히므로, 상태코드와 청크 수로 문구를 나누고 원문은 콘솔에만 남긴다.
   */
  const accessScopeMutation = useMutation({
    mutationFn: (next: AccessScope) =>
      documentsService.updateDocumentAccessScope(doc!.document_id, next),
    onSuccess: (result) => {
      setAccessScope(toEditableAccessScope(result.access_scope))
      queryClient.invalidateQueries({ queryKey: ['documents'] })
    },
    onError: (err: unknown) => {
      // 실패했으면 서버 값으로 되돌린다(낙관적 갱신 없음).
      if (doc) setAccessScope(toEditableAccessScope(doc.access_scope))
      console.error('공개 범위 변경 실패', err)
      toast.error(accessScopeErrorMessage(err, doc?.chunk_count))
    },
  })

  /**
   * 저장 — 제목과 공개 범위를 한 번에 반영한다.
   * 공개 범위는 범용 PATCH가 아니라 전용 API라 호출이 둘로 나뉘지만,
   * 성공 문구는 여기서 한 번만 띄운다(전에는 두 토스트가 겹쳐 떴다).
   * 실패 문구는 각 mutation 의 onError 가 사유별로 띄우므로 여기서는 삼킨다.
   */
  const handleUpdate = async () => {
    if (!title.trim()) {
      toast.error('문서 제목을 입력해주세요.')
      return
    }
    const scopeChanged = Boolean(doc) && accessScope !== toEditableAccessScope(doc!.access_scope)
    try {
      await updateMutation.mutateAsync()
      if (scopeChanged) await accessScopeMutation.mutateAsync(accessScope)
    } catch {
      return
    }
    toast.success('저장되었습니다.')
  }

  if (isLoading) {
    return (
      <div className="p-10 text-center">
        <Loader2 className="text-brand mx-auto size-6 animate-spin" />
      </div>
    )
  }

  if (isError || !doc) {
    return <div className="text-danger p-10 text-center">문서를 찾을 수 없습니다.</div>
  }

  type MetaRow = { label: string; value: string; mono?: boolean }

  // 대화 첨부 문서·대화 ID 행은 두지 않는다. 관리자 채팅 업로드는 임시 파일이라
  // 목록 쿼리가 data_source_type='chat_upload' 를 기본 제외한다
  // (admin-api repositories/documents.py 의 _CHAT_UPLOAD_DATA_SOURCE_TYPE).
  // 그래서 이 화면에 닿는 문서는 항상 is_conversation=false 이고, 두 행은 값이 고정된다.
  // `source_type` 은 xlsx 를 올려도 csv 로 저장된다(0911-02 F1). 의도된 설계라 화면에서 보정하지 않는다.
  const readOnlyMeta: MetaRow[] = [
    { label: 'Document ID', value: doc.document_id, mono: true },
    { label: '문서 유형', value: `${policy.kindLabel}` },
    // 데이터마트만 어느 테이블인지 보여 준다(datamart://<DB>/<테이블>). 파일 유형의 경로는 서버 임시 경로다.
    ...(policy.sourcePathLabel && doc.source_path
      ? [{ label: policy.sourcePathLabel, value: doc.source_path, mono: true }]
      : []),
    { label: '등록일', value: formatDateTime(doc.indexed_at) },
    { label: '수정일', value: formatDateTime(doc.updated_at) },
    // NL2SQL 은 청킹을 타지 않아 항상 0 이다. 빈 값을 굳이 보여주지 않는다.
    ...(policy.showChunkCount
      ? [{ label: '청크 수', value: String(doc.chunk_count), mono: true }]
      : []),
    // '공개 범위'는 위 라디오 영역에서만 보여준다. 같은 값을 두 번 그리지 않는다.
  ]

  const kordocWarnings = doc.parser_metadata?.kordoc_warnings
  const hasWarnings =
    !!kordocWarnings &&
    (Array.isArray(kordocWarnings)
      ? kordocWarnings.length > 0
      : typeof kordocWarnings === 'string'
        ? kordocWarnings.trim().length > 0
        : typeof kordocWarnings === 'object'
          ? Object.keys(kordocWarnings).length > 0
          : true)

  const isFormDisabled = updateMutation.isPending

  // 대화 첨부 문서와 삭제된 문서는 서버가 409로 거부하므로 변경 UI 자체를 노출하지 않는다.
  const isConversationDocument = Boolean(doc.is_conversation)
  const isDeletedDocument = doc.status === 'deleted'
  const canEditAccessScope = !isConversationDocument && !isDeletedDocument
  // 역할 기반 분기는 없앴다. 남은 두 가지는 문서 상태에 따른 서버 제약(409)이다.
  const accessScopeChangeBlockedReason = isConversationDocument
    ? '대화 첨부 문서의 공개 범위는 이 화면에서 바꿀 수 없다'
    : '삭제된 문서의 공개 범위는 바꿀 수 없다'

  return (
    <>
      {/* breadcrumb header */}
      <div className="border-hairline bg-surface flex items-center justify-between border-b px-7 py-3.5">
        <div>
          <div className="text-ink-faint mb-1.5 flex items-center gap-1.5 text-[11.5px]">
            <Link href="/docs" className="hover:text-ink-muted">
              문서 관리
            </Link>
            <ChevronRight className="size-2.5" strokeWidth={2} />
            <span className="font-mono text-[10.5px]">{doc.document_id.split('-')[0]}...</span>
          </div>
          <h1 className="text-ink text-[17px] font-semibold -tracking-[0.3px]">
            {doc.document_title}
          </h1>
        </div>
        <DetailActions doc={doc} onReindex={handleReindex} isReindexing={isReindexing} />
      </div>

      {/* 폭은 품질 리포트와 같게 — 최대폭 제한 없이 콘텐츠 영역을 그대로 채운다.
          품질 리포트 main 이 max-w 없이 lg:px-7 만 쓴다(reports/feedback/page.tsx). */}
      <div className="flex min-h-0 w-full flex-1 flex-col px-7 py-4">
        <div className="border-hairline bg-surface flex min-h-0 flex-1 flex-col overflow-y-auto rounded-[10px] border">
          {reindexNotice && reindexNotice.state !== 'completed' && (
            <ProgressBanner
              title="재색인"
              phase={reindexNotice.state}
              progress={reindexJob?.progress?.progress || 0}
              message={reindexJob?.progress?.message || reindexNotice.message}
              errorMessage={reindexNotice.state === 'failed' ? reindexNotice.message : undefined}
              dismiss={dismissReindexNotice}
            />
          )}

          {hasWarnings && (
            <div className="mx-5 mt-5 rounded-md border border-amber-200 bg-amber-50/50 p-4">
              <div className="mb-2 flex items-center gap-1.5 text-[13px] font-bold text-amber-700">
                <AlertTriangle className="size-4" strokeWidth={2.5} />
                문서 파싱 경고
              </div>
              <div className="text-[12.5px] leading-relaxed text-amber-700/90">
                {Array.isArray(kordocWarnings) ? (
                  <ul className="ml-5 list-disc space-y-1">
                    {kordocWarnings.map((warning, idx) => (
                      <li key={idx}>
                        {warning.message}
                        {warning.page ? `(${warning.page}페이지)` : ''}
                      </li>
                    ))}
                  </ul>
                ) : typeof kordocWarnings === 'string' ? (
                  <p>{kordocWarnings as string}</p>
                ) : (
                  <pre className="whitespace-pre-wrap font-mono text-[11px]">
                    {JSON.stringify(kordocWarnings, null, 2)}
                  </pre>
                )}
              </div>
            </div>
          )}

          {/* 목록 화면과 같은 가로 여백 20px */}
          <div className="px-5 py-6">
            {/* 수정 가능 폼 영역 */}
            <div className="grid grid-cols-2 gap-x-8 gap-y-6 sm:grid-cols-2">
              {/* 문서 제목 */}
              <div className="flex flex-col gap-1.5">
                <span className="text-ink-faint text-[12px] font-medium">
                  문서 제목
                  <span className="text-brand ml-0.5">*</span>
                </span>
                <Input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="문서 제목을 입력하세요"
                  disabled={isFormDisabled}
                />
              </div>

              {/* 공개 범위 — 전용 API를 쓰지만 반영 시점은 아래 저장 버튼이다 */}
              <div className="flex flex-col gap-2">
                <span className="text-ink-faint text-[12px] font-medium">공개 범위</span>
                {canEditAccessScope ? (
                  <>
                    <div className="flex flex-wrap gap-3">
                      {ACCESS_SCOPE_OPTIONS.map((opt) => (
                        <label
                          key={opt.value}
                          className={`flex items-center gap-1.5 text-[13px] ${
                            isFormDisabled || accessScopeMutation.isPending
                              ? 'cursor-not-allowed opacity-50'
                              : 'cursor-pointer'
                          }`}
                        >
                          <input
                            type="radio"
                            name="accessScope"
                            value={opt.value}
                            checked={accessScope === opt.value}
                            onChange={(e) => setAccessScope(e.target.value as AccessScope)}
                            disabled={isFormDisabled || accessScopeMutation.isPending}
                            className="accent-brand"
                          />
                          {opt.label}
                        </label>
                      ))}
                    </div>
                    {/* <span className="text-ink-faint text-[11px]">{policy.accessScopeHint}</span> */}
                  </>
                ) : (
                  <>
                    <span className="text-ink text-[13px]">
                      {accessScopeLabel(doc.access_scope)}
                    </span>
                    <span className="text-ink-faint text-[11px]">
                      {accessScopeChangeBlockedReason}
                    </span>
                  </>
                )}
              </div>
            </div>

            {/* 데이터셋 전용 입력란 — NL2SQL·데이터마트 문서에서만 보인다. 라벨과 글자 수 표시는 정책이 정한다.
                컬럼설명은 입력란 한 칸이다(0911-02 D2). 화면에서 누적을 우회하는 장치를 두지 않는다. */}
            {policy.showDatasetFields && (
              <div className="border-hairline mt-8 flex flex-col gap-6 border-t pt-6">
                <div className="flex flex-col gap-1.5">
                  <span className="text-ink-faint text-[12px] font-medium">
                    {policy.datasetFieldLabels.description}
                  </span>
                  <textarea
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="이 데이터셋이 무엇을 담고 있는지 적어주세요"
                    disabled={isFormDisabled}
                    aria-label={policy.datasetFieldLabels.description}
                    className="border-hairline bg-surface text-ink placeholder:text-ink-faint focus:border-brand focus:ring-brand/15 min-h-[10vh] w-full resize-y rounded-md border px-3 py-2 text-[13px] outline-none focus:ring-2 disabled:opacity-50"
                  />
                  {policy.showDatasetCharCount && (
                    <CharCount length={description.length} max={DESCRIPTION_MAX_LENGTH} />
                  )}
                </div>
                <div className="flex flex-col gap-1.5">
                  <span className="text-ink-faint text-[12px] font-medium">
                    {policy.datasetFieldLabels.columnList}
                  </span>
                  <textarea
                    value={columnList}
                    onChange={(e) => setColumnList(e.target.value)}
                    placeholder="pop_total = 인구수 합계, base_year = 기준연도"
                    disabled={isFormDisabled}
                    aria-label={policy.datasetFieldLabels.columnList}
                    className="border-hairline bg-surface text-ink placeholder:text-ink-faint focus:border-brand focus:ring-brand/15 min-h-[40vh] w-full resize-y rounded-md border px-3 py-2 text-[13px] outline-none focus:ring-2 disabled:opacity-50"
                  />
                  {/* 상한은 서버가 강제한다. 넘긴 채 저장하면 422 가 나므로 입력 중에 미리 보여준다. */}
                  {policy.showDatasetCharCount && (
                    <CharCount length={columnList.length} max={COLUMN_LIST_MAX_LENGTH} />
                  )}
                </div>
              </div>
            )}

            {/* 읽기 전용 메타 정보 */}
            <div className="border-hairline mt-8 border-t pt-6">
              <div className="grid grid-cols-2 gap-x-8 gap-y-7 sm:grid-cols-2">
                {readOnlyMeta.map((m) => (
                  <div key={m.label} className="flex flex-col gap-1.5">
                    <span className="text-ink-faint text-[12px] font-medium">{m.label}</span>
                    <span
                      className={`text-ink text-[13.5px] ${m.mono ? 'tabular font-mono' : ''} break-all`}
                    >
                      {m.value}
                    </span>
                  </div>
                ))}
              </div>
            </div>
            {/* 청크 응답 원본 — 기본 닫힘. NL2SQL 데이터셋은 청크가 없어 패널 자체를 두지 않는다. */}
            {policy.showChunksPanel && (
              <div className="border-hairline mt-8 border-t pt-6">
                <DocumentChunksPanel documentId={id} />
              </div>
            )}

            <div className="mt-6 flex items-center justify-between">
              <Link href="/docs">
                <Button variant="outline">목록으로</Button>
              </Link>
              <Button
                onClick={handleUpdate}
                // 제목이 비어도 버튼은 살려 둔다. 비활성으로 막으면 왜 저장이 안 되는지
                // 알 길이 없어서, 눌렀을 때 handleUpdate 가 토스트로 이유를 알려 준다.
                disabled={updateMutation.isPending || accessScopeMutation.isPending}
              >
                {(updateMutation.isPending || accessScopeMutation.isPending) && (
                  <Loader2 className="mr-2 size-4 animate-spin" />
                )}
                저장
              </Button>
            </div>
          </div>
        </div>
      </div>
    </>
  )
}
