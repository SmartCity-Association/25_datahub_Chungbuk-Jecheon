'use client'

import { speechRecognitionMessages } from 'chat-sdk/constants/speech-recognition-config'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogTitle,
} from '@/shared/ui/atom/alert-dialog'

export type MicPermissionDialogVariant = 'priming' | 'denied'

interface ChatMicPermissionDialogProps {
  open: boolean
  variant: MicPermissionDialogVariant
  onConfirm: () => void
  onCancel: () => void
}

export function ChatMicPermissionDialog({
  open,
  variant,
  onConfirm,
  onCancel,
}: ChatMicPermissionDialogProps) {
  const { permissionDialog, permissionDenied } = speechRecognitionMessages
  const isPriming = variant === 'priming'
  const content = isPriming ? permissionDialog : permissionDenied

  return (
    <AlertDialog open={open} onOpenChange={(next) => !next && onCancel()}>
      <AlertDialogContent className="max-w-[400px] bg-white">
        <AlertDialogTitle>{content.title}</AlertDialogTitle>
        <AlertDialogDescription className="whitespace-pre-line">
          {content.description}
        </AlertDialogDescription>
        <AlertDialogFooter>
          {isPriming && (
            <AlertDialogCancel onClick={onCancel}>{permissionDialog.cancel}</AlertDialogCancel>
          )}
          <AlertDialogAction onClick={onConfirm}>
            {isPriming ? permissionDialog.confirm : permissionDenied.confirm}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
