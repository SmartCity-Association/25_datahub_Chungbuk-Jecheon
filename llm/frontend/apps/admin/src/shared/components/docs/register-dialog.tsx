'use client'

import {
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from 'react'

import { Upload, X, AlertCircle, Loader2 } from 'lucide-react'
import { toast } from 'sonner'

import { useOrgScope } from '@/auth/hooks/use-org-scope'
import { useDocumentUpload } from '@/documents/hooks/use-document-upload'
import {
  documentViewPolicy,
  isFileDocumentKind,
  type DocumentKind,
} from '@/documents/lib/document-kind'
import type { AccessScope } from '@/documents/types'
import {
  ACCESS_SCOPE_OPTIONS,
  DOCUMENT_REGISTER_KIND_OPTIONS,
  DOCUMENT_REGISTER_RULES,
  isAllowedRegisterFile,
  type DocumentRegisterKind,
} from '@/enums/document-options-enum'
import { cn } from '@/lib/utils'
import { Button } from '@/shared/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
  DialogClose,
} from '@/shared/components/ui/dialog'
import { Input } from '@/shared/components/ui/input'
import { formatFileSize } from '@/shared/utils/format-file-size'

import { DatamartRegisterFields, useDatamartRegisterForm } from './datamart-register-fields'
import { RegisterField as Field } from './register-field'

/**
 * 파일명에서 확장자를 떼어 기본 제목을 만든다.
 * 마지막 dot 기준이라 `보고서.v2.pdf` → `보고서.v2`가 되고,
 * dot 로 시작하는 이름(`.env`)이나 dot 없는 이름은 원본을 그대로 쓴다.
 */
function titleFromFileName(fileName: string): string {
  const dot = fileName.lastIndexOf('.')
  if (dot <= 0) return fileName
  return fileName.slice(0, dot)
}

/** 파일 정보 패널의 확장자 칩 텍스트. 대문자로 보여준다. */
function extensionLabel(fileName: string): string {
  const dot = fileName.lastIndexOf('.')
  if (dot <= 0) return 'FILE'
  return fileName.slice(dot + 1).toUpperCase()
}

/** 유형별 안내 문구. 프로토타입 ① 아트보드가 정본이다. */
const KIND_COPY: Record<DocumentRegisterKind, { hint: string; detail: string }> = {
  rag: { hint: 'PDF · 최대 30MB', detail: 'PDF 파일 1개 · 최대 30MB' },
  nl2sql: { hint: 'CSV · XLSX · 최대 200MB', detail: 'CSV 또는 XLSX 파일 1개 · 최대 200MB' },
}

/**
 * 업로드 대기 중인 파일 하나와 그 파일에 적용할 입력값.
 * 한 번에 한 개만 받는다(2026-09-11 결정). 공개 범위 기본값은 서버와 같은 close다.
 */
type UploadEntry = {
  file: File
  title: string
  accessScope: AccessScope
}

export function RegisterDialog() {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [kind, setKind] = useState<DocumentKind>('rag')
  const [entry, setEntry] = useState<UploadEntry | null>(null)
  const [sizeError, setSizeError] = useState<string | null>(null)
  const [isDragging, setIsDragging] = useState(false)

  const { orgCode } = useOrgScope()
  const { registerOpen, closeRegisterDialog, startUpload, isUploading } = useDocumentUpload()

  // 데이터마트 갈래는 파일 규칙이 없다. 파일 갈래 코드가 쓰는 규칙은 마지막 파일 유형 기준으로 둔다.
  const fileKind: DocumentRegisterKind = isFileDocumentKind(kind) ? kind : 'rag'
  const isFileFlow = isFileDocumentKind(kind)
  const rule = DOCUMENT_REGISTER_RULES[fileKind]
  const copy = KIND_COPY[fileKind]

  const datamart = useDatamartRegisterForm({ open: registerOpen, onRegistered: closeRegisterDialog })
  const isBusy = isUploading || datamart.isPending

  // 다이얼로그가 닫히면 입력값 초기화
  useEffect(() => {
    if (!registerOpen) {
      setKind('rag')
      setEntry(null)
      setSizeError(null)
      setIsDragging(false)
    }
  }, [registerOpen])

  /**
   * 유형을 바꾸면 올려둔 파일을 버리고 정보 패널을 비운다.
   * 유형이 바뀌면 허용 확장자와 상한이 모두 달라져서 기존 파일의 검증 결과를 그대로 쓸 수 없다.
   */
  const switchKind = (next: DocumentKind) => {
    if (kind === next) return
    setKind(next)
    setEntry(null)
    setSizeError(null)
    datamart.reset()
  }

  /**
   * 파일 하나만 받는다. 이미 담긴 파일이 있으면 교체한다.
   * 상한을 넘는 파일은 패널에 담지 않고 업로드 영역 하단 문구로 거부한다.
   */
  const pickFile = (picked: File[]) => {
    const file = picked[0]
    if (!file) return

    if (!isAllowedRegisterFile(file.name, fileKind)) {
      setSizeError(null)
      toast.error(
        `지원하지 않는 파일 형식입니다. (허용: ${rule.extensions.map((e) => e.toUpperCase()).join(', ')})`
      )
      return
    }
    if (file.size > rule.maxSizeMb * 1024 * 1024) {
      setEntry(null)
      setSizeError('파일 최대 크기를 초과했습니다.')
      return
    }

    setSizeError(null)
    setEntry({ file, title: titleFromFileName(file.name), accessScope: 'close' })
  }

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    pickFile(Array.from(e.target.files ?? []))
    e.target.value = ''
  }

  const handleDragOver = (e: DragEvent<HTMLButtonElement>) => {
    e.preventDefault()
    e.stopPropagation()
    if (!isUploading) setIsDragging(true)
  }

  const handleDragLeave = (e: DragEvent<HTMLButtonElement>) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
  }

  const handleDrop = (e: DragEvent<HTMLButtonElement>) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)

    if (isUploading) return

    pickFile(Array.from(e.dataTransfer.files ?? []))
  }

  const handleSubmit = () => {
    if (!isFileFlow) {
      datamart.submit()
      return
    }
    if (!entry) {
      toast.error('파일을 선택해주세요.')
      return
    }
    if (!entry.title.trim()) {
      toast.error('파일명을 입력해주세요.')
      return
    }

    const formData = new FormData()
    formData.append('file', entry.file)

    if (orgCode) {
      formData.append('organization_code', orgCode)
    }

    // 문서 유형(출처)·부서명 입력 필드 제거: 서버에 값을 보내지 않아 NULL로 저장된다.
    // 화면의 '파일 유형'도 보내지 않는다 — 백엔드가 확장자로 라우팅한다(계약 §1.3).
    formData.append('document_title', entry.title.trim())
    // 서버 기본값도 close지만, 화면에서 고른 값을 항상 명시해 보낸다.
    formData.append('access_scope', entry.accessScope)

    // 업로드 접수 시 Provider가 다이얼로그를 닫고 진행 배너를 표시한다.
    startUpload(formData)
  }

  return (
    <Dialog
      open={registerOpen}
      onOpenChange={isBusy ? undefined : (v) => !v && closeRegisterDialog()}
    >
      <DialogContent className="max-w-[580px]">
        <DialogHeader>
          <DialogTitle>문서 등록</DialogTitle>
        </DialogHeader>

        <div className="flex flex-col gap-3.5 overflow-y-auto px-5 py-[18px]">
          <Field label="파일 유형" required>
            <div className="flex gap-2">
              {DOCUMENT_REGISTER_KIND_OPTIONS.map((option) => {
                const selected = kind === option.value
                return (
                  <button
                    key={option.value}
                    type="button"
                    disabled={isBusy}
                    aria-pressed={selected}
                    onClick={() => switchKind(option.value)}
                    className={cn(
                      'h-9 flex-1 rounded-md border text-[13px] transition-colors',
                      selected
                        ? 'border-brand bg-brand-soft text-brand-text font-semibold'
                        : 'border-hairline bg-surface text-ink-muted hover:bg-surface-muted',
                      isBusy && 'cursor-not-allowed opacity-50'
                    )}
                  >
                    {option.label}
                  </button>
                )
              })}
            </div>
          </Field>

          {/* 데이터마트는 파일 대신 테이블 이름으로 등록한다. 업로드 큐를 쓰지 않는 동기 등록이다. */}
          {!isFileFlow && <DatamartRegisterFields form={datamart} />}

          {/* 업로드 패널과 파일 정보 패널은 교대로 보인다. 파일이 담기면 업로드 패널을 숨긴다. */}
          {isFileFlow && !entry && (
            <Field label="파일 업로드" required hint={copy.hint}>
              <input
                type="file"
                className="hidden"
                ref={fileInputRef}
                accept={rule.accept}
                onChange={handleFileChange}
                disabled={isUploading}
              />
              {/* div + onClick 은 키보드로 닿지 않는다. 버튼으로 두면 Enter·Space가 기본으로 먹는다. */}
              <button
                type="button"
                disabled={isUploading}
                className={cn(
                  'border-brand bg-brand-soft hover:bg-brand/10 flex w-full cursor-pointer flex-col items-center gap-2 rounded-[9px] border-[1.5px] border-dashed px-4 py-5 text-center transition-colors',
                  isUploading && 'cursor-not-allowed opacity-50',
                  isDragging && 'bg-brand/10 border-brand/50'
                )}
                onClick={() => !isUploading && fileInputRef.current?.click()}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
              >
                <div className="bg-surface text-brand flex size-9 items-center justify-center rounded-[9px]">
                  <Upload className="h-[18px] w-[18px]" strokeWidth={1.8} />
                </div>
                <div className="text-ink text-[13px]">
                  <b className="text-brand-text font-semibold">파일 선택</b> 하거나 여기로 끌어다
                  놓으세요
                </div>
                <div className="text-ink-faint text-[11px]">{copy.detail}</div>
              </button>

              {/* 용량 초과는 toast 가 아니라 업로드 영역 하단 인라인 문구다(프로토타입 ①-2-1). */}
              {sizeError && (
                <div role="alert" className="flex items-center gap-1.5 text-[11.5px] text-red-600">
                  <AlertCircle className="size-3.5 shrink-0" strokeWidth={2} />
                  {sizeError}
                </div>
              )}
            </Field>
          )}

          {isFileFlow && entry && (
            <Field label="파일 정보">
              <div className="border-hairline bg-surface flex flex-col gap-3 rounded-md border p-3">
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      'shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-none',
                      documentViewPolicy(kind).highlightKindChip
                        ? 'bg-brand-soft border-brand-200 text-brand-text'
                        : 'bg-surface-muted border-hairline text-ink-muted'
                    )}
                  >
                    {extensionLabel(entry.file.name)}
                  </span>
                  <Input
                    value={entry.title}
                    onChange={(e) => setEntry({ ...entry, title: e.target.value })}
                    placeholder="파일명을 입력하세요"
                    disabled={isUploading}
                    aria-label={`${entry.file.name} 파일명`}
                    className="min-w-0 flex-1"
                  />
                  <button
                    type="button"
                    className="text-ink-faint hover:text-ink shrink-0"
                    onClick={() => setEntry(null)}
                    disabled={isUploading}
                    aria-label={`${entry.file.name} 제거`}
                  >
                    <X className="size-3.5" strokeWidth={1.8} />
                  </button>
                </div>

                <div className="tabular text-ink-faint truncate text-[11px]">
                  {formatFileSize(entry.file.size)} · {entry.file.name}
                </div>

                <div className="flex items-center gap-4">
                  <span className="text-ink text-[12px] font-medium">공개 여부</span>
                  {ACCESS_SCOPE_OPTIONS.map((option) => (
                    <label
                      key={option.value}
                      className="text-ink-muted flex cursor-pointer items-center gap-1.5 text-[13px]"
                    >
                      <input
                        type="radio"
                        name="register-access-scope"
                        value={option.value}
                        checked={entry.accessScope === option.value}
                        onChange={() =>
                          setEntry({ ...entry, accessScope: option.value as AccessScope })
                        }
                        disabled={isUploading}
                        className="accent-brand size-3.5"
                      />
                      {option.label}
                    </label>
                  ))}
                </div>
              </div>
            </Field>
          )}
        </div>

        <DialogFooter>
          <div className="flex gap-2">
            <DialogClose asChild>
              <Button variant="outline" disabled={isBusy}>
                취소
              </Button>
            </DialogClose>
            {isFileFlow ? (
              <Button onClick={handleSubmit} disabled={isUploading || !entry}>
                {isUploading && <Loader2 className="mr-2 size-4 animate-spin" />}
                {isUploading ? '업로드 중...' : '등록하기'}
              </Button>
            ) : (
              <Button onClick={handleSubmit} disabled={!datamart.canSubmit}>
                {datamart.isRegistering && <Loader2 className="mr-2 size-4 animate-spin" />}
                {datamart.isRegistering ? '등록 중...' : '등록하기'}
              </Button>
            )}
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
