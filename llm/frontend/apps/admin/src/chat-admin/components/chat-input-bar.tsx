'use client'

import { useRef, useState, type ChangeEvent, type KeyboardEvent } from 'react'

import { ArrowUp, Loader2, Paperclip, X } from 'lucide-react'
import { toast } from 'sonner'

import type {
  ConversationFile,
  ConversationFileScope,
} from '@/chat-admin/hooks/use-conversation-files'
import {
  DOCUMENT_UPLOAD_ACCEPT,
  DOCUMENT_UPLOAD_ALLOWED_EXTENSIONS,
  isAllowedDocumentFile,
} from '@/enums/document-options-enum'

import { ChatVoiceInput } from './chat-voice-input'

type Props = {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  /** 대화 첨부 문서. 대화가 선택되지 않았으면 빈 배열이다. */
  /**
   * 아직 질의에 쓰이지 않은 첨부. 질의를 보내고 나면 호출부가 빈 배열을 준다
   * (업로드된 문서는 질의 후 삭제할 수 없다 — 그때는 헤더의 건수 표시만 남는다).
   */
  files?: ConversationFile[]
  onAttach?: (files: File[], accessScope: ConversationFileScope) => void
  onDeleteFile?: (documentId: string) => void
  /** 첨부 자체가 불가능한 화면(일반 질의)이면 버튼을 그리지 않는다. */
  attachHidden?: boolean
  attachDisabled?: boolean
  /** 첨부가 막힌 이유. 툴팁으로 보여준다. */
  attachDisabledReason?: string
  isUploading?: boolean
  /** 질문 입력·전송을 막는다. 문서 기반 질의에서 첨부가 준비되기 전 상태 등. */
  inputDisabled?: boolean
  /** 입력창 안내 문구. 막힌 이유를 여기서 알린다. */
  placeholder?: string
}

export function ChatInputBar({
  value,
  onChange,
  onSend,
  files = [],
  onAttach,
  onDeleteFile,
  attachHidden = false,
  attachDisabled = false,
  attachDisabledReason = '대화를 시작한 뒤 첨부할 수 있습니다.',
  isUploading = false,
  inputDisabled = false,
  placeholder = '질문을 입력하세요. Shift+Enter로 줄바꿈',
}: Props) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  // 첨부 공개 범위. 화면 선택 UI는 숨기고 서버와 같은 기본값 close로 고정한다.
  const [attachScope] = useState<ConversationFileScope>('close')
  // 음성 입력 중에는 대민 챗봇처럼 입력과 첨부, 전송을 잠근다.
  const [isVoiceActive, setIsVoiceActive] = useState(false)
  const inputLocked = inputDisabled || isVoiceActive

  const handleVoiceTranscript = (text: string) => {
    onChange(value ? `${value} ${text}` : text)
  }

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const picked = Array.from(event.target.files ?? [])
    // accept는 브라우저 힌트일 뿐이라(드래그·"모든 파일" 선택으로 뚫린다) 확장자를 다시 검사한다.
    const rejected = picked.filter((file) => !isAllowedDocumentFile(file.name))
    const accepted = picked.filter((file) => isAllowedDocumentFile(file.name))
    if (rejected.length > 0) {
      const allowed = DOCUMENT_UPLOAD_ALLOWED_EXTENSIONS.map((e) => e.toUpperCase()).join(', ')
      toast.error(`${allowed} 파일만 첨부할 수 있습니다: ${rejected.map((f) => f.name).join(', ')}`)
    }
    if (accepted.length > 0) onAttach?.(accepted, attachScope)
    // 같은 파일을 다시 골라도 change가 발생하도록 값을 비운다.
    event.target.value = ''
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (inputLocked) return
    // 한글 IME 조합 중 Enter는 무시한다. 조합 중 전송하면 입력 초기화 뒤
    // IME가 마지막 글자를 다시 커밋해 입력창에 한 글자가 남는다.
    if (event.nativeEvent.isComposing) return
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      onSend()
    }
  }

  return (
    <div className="border-hairline bg-surface border-t px-7 pb-3.5 pt-3">
      <div className="border-input bg-surface shadow-card flex flex-col rounded-lg border">
        {files.length > 0 ? (
          <div className="border-hairline flex flex-wrap gap-1.5 border-b px-3.5 py-2">
            {files.map((file) => (
              <span
                key={file.document_id}
                className="border-hairline bg-surface-muted text-ink-muted flex items-center gap-1.5 rounded-[7px] border px-2 py-1 text-[11.5px]"
              >
                {/* 파일명만 보여준다. 대민 챗봇 첨부 칩(ChatFileCard)도 공개 범위·색인 상태를
                    노출하지 않는다 — 사용자가 고를 수 없는 값이라 안내가 되지 않는다. */}
                {file.filename}
                <button
                  type="button"
                  onClick={() => onDeleteFile?.(file.document_id)}
                  aria-label={`${file.filename} 첨부 삭제`}
                  className="hover:text-danger transition-colors"
                >
                  <X className="h-[12px] w-[12px]" strokeWidth={1.8} />
                </button>
              </span>
            ))}
          </div>
        ) : null}
        <div className="flex items-end gap-2 py-2.5 pl-3.5 pr-2.5">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            hidden
            accept={DOCUMENT_UPLOAD_ACCEPT}
            onChange={handleFileChange}
          />
          {attachHidden ? null : (
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={attachDisabled || isUploading || isVoiceActive}
              title={attachDisabled ? attachDisabledReason : 'PDF 파일 첨부'}
              className="hover:bg-surface-muted flex size-7 items-center justify-center rounded-[7px] transition-colors disabled:opacity-40"
              aria-label="파일 첨부"
            >
              {isUploading ? (
                <Loader2
                  className="text-ink-faint h-[17px] w-[17px] animate-spin"
                  strokeWidth={1.7}
                />
              ) : (
                <Paperclip className="text-ink-faint h-[17px] w-[17px]" strokeWidth={1.7} />
              )}
            </button>
          )}
          <textarea
            ref={textareaRef}
            value={value}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            disabled={inputLocked}
            placeholder={placeholder}
            className="text-ink placeholder:text-ink-faint max-h-32 flex-1 resize-none bg-transparent py-1 text-[14px] leading-normal outline-none disabled:cursor-not-allowed"
          />
          <ChatVoiceInput
            onTranscript={handleVoiceTranscript}
            onActiveChange={setIsVoiceActive}
            disabled={inputDisabled}
          />
          <button
            type="button"
            onClick={onSend}
            disabled={inputLocked || value.trim().length === 0}
            className="bg-brand shadow-cta hover:bg-brand-600 flex h-[30px] w-[30px] items-center justify-center rounded-lg transition-colors disabled:opacity-40"
            aria-label="전송"
          >
            <ArrowUp className="h-[15px] w-[15px] text-white" strokeWidth={2} />
          </button>
        </div>
      </div>
      <p className="text-ink-faint mt-2 text-center text-[11px]">
        AI가 생성한 답변은 실제와 다를 수 있으니 중요한 정보는 반드시 확인해 주세요.
      </p>
    </div>
  )
}
