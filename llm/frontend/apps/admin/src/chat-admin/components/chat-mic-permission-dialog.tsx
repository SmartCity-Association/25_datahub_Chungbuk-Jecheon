'use client'

import { speechRecognitionMessages } from '@/chat-admin/lib/speech-recognition-config'
import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from '@/shared/components/ui/dialog'

export type MicPermissionDialogVariant = 'priming' | 'denied'

type Props = {
  open: boolean
  variant: MicPermissionDialogVariant
  onConfirm: () => void
  onCancel: () => void
}

export function ChatMicPermissionDialog({ open, variant, onConfirm, onCancel }: Props) {
  const { permissionDialog, permissionDenied } = speechRecognitionMessages
  const isPriming = variant === 'priming'
  const content = isPriming ? permissionDialog : permissionDenied

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onCancel()}>
      <DialogContent className="max-w-[400px]" showClose={false}>
        <div className="px-5 pb-4 pt-5">
          <DialogTitle>{content.title}</DialogTitle>
          <DialogDescription className="text-ink-muted mt-1.5 whitespace-pre-line text-[12.5px] leading-relaxed">
            {content.description}
          </DialogDescription>
        </div>
        <div className="border-hairline bg-surface-muted flex justify-end gap-2 border-t px-5 py-3">
          {isPriming ? (
            <Button variant="outline" onClick={onCancel}>
              {permissionDialog.cancel}
            </Button>
          ) : null}
          <Button onClick={onConfirm}>
            {isPriming ? permissionDialog.confirm : permissionDenied.confirm}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
