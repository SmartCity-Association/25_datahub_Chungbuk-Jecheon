'use client'

import { useEffect, useState } from 'react'

// EyeOff·RotateCw 는 아래 주석 처리한 '검색 제외'·'재색인' 버튼이 쓰던 아이콘이다.
import { Download, Loader2, ArchiveRestore, ShieldAlert, CheckCircle2, AlertCircle } from 'lucide-react'

import { useDocumentAction } from '@/documents/hooks/use-document-actions'
import { useDownloadDocument } from '@/documents/hooks/use-download'
import { documentViewPolicy, getDocumentKind } from '@/documents/lib/document-kind'
import { DocumentDetail } from '@/documents/types'
import { Button } from '@/shared/components/ui/button'

import { DeleteDialog } from './delete-dialog'

/**
 * 문서 상세 상단 액션.
 *
 * '재색인'과 '검색 제외'는 화면에서 감춘다(주석 처리). 되살릴 때 바로 쓰도록
 * 호출부 계약(onReindex/isReindexing)과 DeleteDialog 는 그대로 둔다.
 */
export function DetailActions({
  doc,
  onReindex: _onReindex,
  isReindexing: _isReindexing,
}: {
  doc: DocumentDetail
  onReindex?: () => void
  isReindexing?: boolean
}) {
  const isDisabled = doc.status === 'disabled'
  const isDeleted = doc.status === 'deleted'
  const policy = documentViewPolicy(getDocumentKind(doc))
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [physicalDeleteOpen, setPhysicalDeleteOpen] = useState(false)
  const [restoreNotice, setRestoreNotice] = useState<{
    state: 'progress' | 'completed' | 'failed'
    message: string
  } | null>(null)

  const { mutate: downloadDoc, isPending: isDownloading } = useDownloadDocument()
  const { mutate: restoreMutate, isPending: isRestoring } = useDocumentAction('restore')

  useEffect(() => {
    if (doc.status === 'disabled') {
      setRestoreNotice(null)
    }
  }, [doc.document_id, doc.status])

  const handleRestore = () => {
    if (!window.confirm('문서를 복구하시겠습니까?')) return
    setRestoreNotice({
      state: 'progress',
      message: '문서를 RAG 검색 대상으로 다시 복구하는 중입니다.',
    })
    restoreMutate(doc.document_id, {
      onSuccess: () => {
        setRestoreNotice({
          state: 'completed',
          message: '문서가 복구되었습니다. 다시 RAG 검색과 답변에 포함됩니다.',
        })
      },
      onError: (err: Error) => {
        setRestoreNotice({
          state: 'failed',
          message: `복구 실패: ${err.message}`,
        })
      },
    })
  }

  return (
    <>
      <div className="flex flex-wrap items-center gap-1.5">
        {/* 원본 파일이 없는 유형(데이터마트)은 서버가 항상 409 를 돌려주므로 버튼을 두지 않는다. */}
        {policy.showDownload && (
          <Button variant="outline" onClick={() => downloadDoc(doc.document_id)} disabled={isDownloading}>
            {isDownloading ? <Loader2 className="size-3 animate-spin" strokeWidth={1.8} /> : <Download className="size-3" strokeWidth={1.8} />}
            다운로드
          </Button>
        )}
        {/* 재색인 — 요청으로 숨김
        <Button variant="outline" onClick={_onReindex} disabled={_isReindexing}>
          {_isReindexing ? <Loader2 className="size-3 animate-spin" strokeWidth={1.8} /> : <RotateCw className="size-3" strokeWidth={1.8} />}
          재색인
        </Button>
        */}
        {isDisabled && restoreNotice?.state !== 'completed' && (
          <Button variant="outline" onClick={handleRestore} disabled={isRestoring}>
            {isRestoring ? <Loader2 className="size-3 animate-spin" strokeWidth={1.8} /> : <ArchiveRestore className="size-3" strokeWidth={1.8} />}
            복구
          </Button>
        )}
        {/* 검색 제외 — 요청으로 숨김
        {!isDisabled && !isDeleted && (
          <Button variant="destructiveOutline" onClick={() => setDeleteOpen(true)}>
            <EyeOff className="size-3" strokeWidth={1.8} />
            검색 제외
          </Button>
        )}
        */}
        {!isDeleted && (
          <Button variant="destructive" onClick={() => setPhysicalDeleteOpen(true)}>
            <ShieldAlert className="size-3" strokeWidth={1.8} />
            영구 삭제
          </Button>
        )}
      </div>
      {restoreNotice && (
        <div
          className={`mt-2 flex max-w-screen-sm items-start gap-2 rounded-md border px-3 py-2 text-[12px] leading-relaxed ${
            restoreNotice.state === 'failed'
              ? 'border-danger-border bg-danger-bg text-danger'
              : restoreNotice.state === 'completed'
                ? 'border-success-border bg-success-bg text-success-text'
                : 'border-warning-border bg-warning-bg text-warning-text'
          }`}
        >
          {restoreNotice.state === 'progress' ? (
            <Loader2 className="mt-0.5 size-3.5 flex-shrink-0 animate-spin" strokeWidth={2} />
          ) : restoreNotice.state === 'completed' ? (
            <CheckCircle2 className="mt-0.5 size-3.5 flex-shrink-0" strokeWidth={2} />
          ) : (
            <AlertCircle className="mt-0.5 size-3.5 flex-shrink-0" strokeWidth={2} />
          )}
          <div className="min-w-0">{restoreNotice.message}</div>
        </div>
      )}
      <DeleteDialog open={deleteOpen} onOpenChange={setDeleteOpen} doc={doc} isPhysical={false} />
      <DeleteDialog open={physicalDeleteOpen} onOpenChange={setPhysicalDeleteOpen} doc={doc} isPhysical={true} />
    </>
  )
}
