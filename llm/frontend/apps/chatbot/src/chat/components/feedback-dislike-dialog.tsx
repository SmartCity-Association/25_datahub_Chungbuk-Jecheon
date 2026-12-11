'use client'

import { useEffect, useState } from 'react'

import { Button } from '@/shared/ui/atom/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/shared/ui/atom/dialog'
import { Textarea } from '@/shared/ui/atom/textarea'

import { DislikeReason } from 'chat-sdk/types/feedback'

const REASON_OPTIONS: { value: DislikeReason; label: string }[] = [
  {
    value: DislikeReason.IncorrectOrIncomplete,
    label: '올바르지 않거나 끝까지 작성되지 않음',
  },
  { value: DislikeReason.IrrelevantSources, label: '관련 없는 자료를 사용했음' },
  { value: DislikeReason.MissingInformation, label: '필요한 정보를 찾지 못했음' },
  { value: DislikeReason.StyleOrTone, label: '스타일 또는 어조' },
  { value: DislikeReason.Other, label: '기타' },
]

interface FeedbackDislikeDialogProps {
  open: boolean
  submitting?: boolean
  onOpenChange: (open: boolean) => void
  onSubmit: (data: { dislike_reasons: DislikeReason[]; comment: string | null }) => void
}

export function FeedbackDislikeDialog({
  open,
  submitting = false,
  onOpenChange,
  onSubmit,
}: FeedbackDislikeDialogProps) {
  const [selected, setSelected] = useState<Set<DislikeReason>>(new Set())
  const [comment, setComment] = useState('')
  const isOtherOnly = selected.size === 1 && selected.has(DislikeReason.Other)
  const commentRequired = isOtherOnly && comment.trim().length === 0

  useEffect(() => {
    if (!open) {
      setSelected(new Set())
      setComment('')
    }
  }, [open])

  const toggleReason = (reason: DislikeReason) => {
    setSelected((current) => {
      const next = new Set(current)
      if (next.has(reason)) next.delete(reason)
      else next.add(reason)
      return next
    })
  }

  const handleOpenChange = (nextOpen: boolean) => {
    if (submitting) return
    onOpenChange(nextOpen)
  }

  const handleSubmit = () => {
    const dislikeReasons = REASON_OPTIONS.map(({ value }) => value).filter((reason) =>
      selected.has(reason)
    )
    if (dislikeReasons.length === 0 || submitting) return
    onSubmit({
      dislike_reasons: dislikeReasons,
      comment: comment.trim() || null,
    })
  }

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="gap-5 bg-white sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>피드백 공유</DialogTitle>
          <DialogDescription>답변이 도움이 되지 않은 이유를 모두 선택해 주세요.</DialogDescription>
        </DialogHeader>

        <div className="flex flex-wrap gap-2">
          {REASON_OPTIONS.map(({ value, label }) => {
            const isSelected = selected.has(value)
            return (
              <button
                key={value}
                type="button"
                aria-pressed={isSelected}
                disabled={submitting}
                onClick={() => toggleReason(value)}
                className={
                  isSelected
                    ? 'rounded-full border border-blue-600 bg-blue-50 px-3 py-2 text-left text-[13px] font-medium text-blue-700'
                    : 'rounded-full border border-slate-300 bg-white px-3 py-2 text-left text-[13px] text-slate-700 hover:bg-slate-50'
                }
              >
                {label}
              </button>
            )
          })}
        </div>

        <Textarea
          value={comment}
          disabled={submitting}
          onChange={(event) => setComment(event.target.value)}
          placeholder="공유 세부 정보(선택)"
          maxLength={2000}
          className="min-h-28 resize-y text-[13px]"
        />
        {isOtherOnly && (
          <p className="-mt-3 text-[11px] text-slate-500">
            기타만 선택한 경우 공유 세부 정보를 입력해 주세요.
          </p>
        )}

        <DialogFooter className="items-center sm:justify-between">
          <p className="text-[11px] text-slate-500">피드백은 서비스 개선에 활용됩니다.</p>
          <Button
            type="button"
            size="sm"
            loading={submitting}
            disabled={selected.size === 0 || commentRequired}
            onClick={handleSubmit}
          >
            제출
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
