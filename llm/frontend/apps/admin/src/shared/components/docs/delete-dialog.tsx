'use client'

import { useEffect, useState } from 'react'

import { useRouter } from 'next/navigation'

import { AlertTriangle, Loader2 } from 'lucide-react'

import { useDocumentAction } from '@/documents/hooks/use-document-actions'
import { documentViewPolicy, getDocumentKind } from '@/documents/lib/document-kind'
import { DocumentDetail } from '@/documents/types'
import { Button } from '@/shared/components/ui/button'
import { Dialog, DialogContent, DialogClose } from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'

type Props = { 
  open: boolean; 
  onOpenChange: (v: boolean) => void; 
  doc: DocumentDetail;
  isPhysical?: boolean;
}

export function DeleteDialog({ open, onOpenChange, doc, isPhysical = false }: Props) {
  const router = useRouter()
  const { mutate, isPending } = useDocumentAction(isPhysical ? 'physical_delete' : 'logical_delete')
  const [reason, setReason] = useState('')
  const policy = documentViewPolicy(getDocumentKind(doc))

  useEffect(() => {
    if (!open) setReason('')
  }, [open])

  const trimmedReason = reason.trim()
  const reasonMissing = isPhysical && !trimmedReason

  const handleDelete = () => {
    if (reasonMissing) return
    mutate(doc.document_id, {
      reason: isPhysical ? trimmedReason : undefined,
      onSuccess: () => {
        onOpenChange(false)
        router.push('/docs')
      },
      onError: (err) => {
        alert(`${isPhysical ? '영구 삭제' : '검색 제외'} 실패: ${err.message}`)
      }
    })
  }

  return (
    <Dialog open={open} onOpenChange={isPending ? undefined : onOpenChange}>
      <DialogContent className="max-w-[420px]" showClose={false}>
        <div className="px-5 pb-4 pt-5">
          <div className="flex items-start gap-3">
            <div className="bg-danger-bg text-danger flex size-9 flex-shrink-0 items-center justify-center rounded-[9px]">
              <AlertTriangle className="h-[18px] w-[18px]" strokeWidth={1.8} />
            </div>
            <div className="min-w-0 flex-1">
              <h3 className="text-ink text-[14px] font-semibold -tracking-[0.2px]">
                {isPhysical ? '이 문서를 영구 삭제할까요?' : '이 문서를 검색 대상에서 제외할까요?'}
              </h3>
              <p className="text-ink-muted mt-1.5 text-[12.5px] leading-relaxed">
                {isPhysical
                  ? policy.physicalDeleteNotice
                  : '원본 문서와 메타데이터는 보존되며, 챗봇 답변과 RAG 검색 결과에서만 제외됩니다.'}
              </p>
            </div>
          </div>

          <div className="bg-surface-muted border-hairline mt-3.5 flex items-center gap-2.5 rounded-md border p-3">
            <div className="bg-surface border-hairline flex size-7 items-center justify-center rounded-md border font-mono text-[9px] font-bold text-[#d44]">
              DOC
            </div>
            <div className="min-w-0 flex-1">
              <div className="text-ink truncate text-[12.5px] font-medium">{doc.document_title}</div>
              <div className="text-ink-faint tabular mt-0.5 font-mono text-[11px]">
                {doc.document_id.split('-')[0]}...
                {/* 청크가 없는 유형(NL2SQL·데이터마트)은 항상 0 이라 유형 라벨로 대신한다. */}
                {policy.showChunkCount ? ` · ${doc.chunk_count} 청크` : ` · ${policy.kindLabel}`}
              </div>
            </div>
          </div>

          {isPhysical && (
            <div className="mt-3.5 flex flex-col gap-1.5">
              <div className="flex items-center gap-1">
                <label className="text-ink text-[12px] font-medium">삭제 사유</label>
                <span className="text-brand text-xs">*</span>
              </div>
              <Input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="예: 개인정보 포함 문서 파기 요청"
                disabled={isPending}
                maxLength={500}
              />
              <p className="text-ink-faint text-[11px]">사유는 감사 로그에 기록됩니다.</p>
            </div>
          )}

        </div>

        <div className="border-hairline bg-surface-muted flex justify-end gap-2 border-t px-5 py-3">
          <DialogClose asChild>
            <Button variant="outline" disabled={isPending}>취소</Button>
          </DialogClose>
          <Button
            variant="destructive"
            onClick={handleDelete}
            disabled={isPending || reasonMissing}
          >
            {isPending && <Loader2 className="mr-2 size-4 animate-spin" />}
            {isPhysical ? '영구 삭제' : '검색 제외하기'}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
