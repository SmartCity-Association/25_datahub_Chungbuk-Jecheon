'use client'

import { useEffect, useRef, useState, type KeyboardEvent } from 'react'

import { AlertCircle, CheckCircle2, Loader2 } from 'lucide-react'
import { toast } from 'sonner'

import { useOrgScope } from '@/auth/hooks/use-org-scope'
import { useRegisterDatamartTable, useValidateDatamartTable } from '@/documents/hooks/use-datamart'
import { datamartErrorMessage } from '@/documents/lib/datamart-error'
import {
  DATAMART_TABLE_NAME_MAX_LENGTH,
  type AccessScope,
  type DatamartValidateResponse,
} from '@/documents/types'
import { ACCESS_SCOPE_OPTIONS } from '@/enums/document-options-enum'
import { Button } from '@/shared/components/ui/button'
import { Input } from '@/shared/components/ui/input'

import { RegisterField as Field } from './register-field'

// 검증 응답이 빨라도 스피너가 깜빡이고 사라지지 않도록 최소 표시 시간을 둔다.
export const DATAMART_VALIDATE_MIN_SPINNER_MS = 1500
export const DATAMART_WHITESPACE_NOTICE = '문자열에 공백을 제거하고 검증합니다.'
export const DATAMART_VALIDATED_NOTICE = '등록 가능합니다.'

/** 테이블 이름에는 공백이 들어갈 수 없다(백엔드 TABLE_NAME_RE). 앞뒤·중간 공백을 모두 지운다. */
function removeWhitespace(value: string): string {
  return value.replace(/\s+/g, '')
}

/**
 * 데이터마트 등록 입력 상태.
 *
 * 흐름은 테이블 이름 입력 → 검증(저장 없음) → 제목·공개 여부 → 등록(동기 201)이다.
 * 일반 문서·NL2SQL 등록처럼 제목과 공개 여부만 받는다. 설명·컬럼설명은 보내지 않아
 * 서버가 데이터마트 컬럼 정보로 `column_list` 를 만든다.
 * 등록 버튼은 다이얼로그 푸터에 있으므로 상태를 훅으로 올려 다이얼로그와 나눠 쓴다.
 * 검증 뒤에 테이블 이름을 고치면 검증 결과를 버린다.
 */
export function useDatamartRegisterForm({
  open,
  onRegistered,
}: {
  open: boolean
  onRegistered: () => void
}) {
  const { orgCode } = useOrgScope()
  const validateMutation = useValidateDatamartTable()
  const registerMutation = useRegisterDatamartTable()

  const [tableName, setTableNameState] = useState('')
  const [validated, setValidated] = useState<DatamartValidateResponse | null>(null)
  const [title, setTitle] = useState('')
  const [accessScope, setAccessScope] = useState<AccessScope>('close')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  // mutation 의 isPending 과 달리 최소 표시 시간까지 켜져 있는 스피너 상태다.
  const [isValidating, setIsValidating] = useState(false)
  // 지연 중에 다이얼로그가 닫히거나 이름이 바뀌면 늦게 도착한 결과를 버린다.
  const validateRequestId = useRef(0)

  const reset = () => {
    validateRequestId.current += 1
    setIsValidating(false)
    setNotice(null)
    setTableNameState('')
    setValidated(null)
    setTitle('')
    setAccessScope('close')
    setError(null)
    validateMutation.reset()
    registerMutation.reset()
  }

  // 다이얼로그가 닫히면 입력값 초기화. 파일 갈래의 초기화와 같은 시점이다.
  useEffect(() => {
    if (!open) reset()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  const setTableName = (next: string) => {
    validateRequestId.current += 1
    setIsValidating(false)
    setNotice(null)
    setTableNameState(next)
    if (validated) setValidated(null)
    setError(null)
  }

  const isRegistering = registerMutation.isPending
  const isPending = isValidating || validateMutation.isPending || isRegistering
  const cleanedTableName = removeWhitespace(tableName)

  const validate = () => {
    if (!cleanedTableName || isPending) return
    // 공백을 지운 이름을 입력란에도 반영해, 무엇을 검증했는지 화면과 요청이 같게 한다.
    if (cleanedTableName !== tableName) {
      setTableNameState(cleanedTableName)
      setNotice(DATAMART_WHITESPACE_NOTICE)
    } else {
      setNotice(null)
    }
    setError(null)
    setIsValidating(true)
    const requestId = ++validateRequestId.current
    const startedAt = Date.now()
    const settle = (apply: () => void) => {
      const wait = Math.max(0, DATAMART_VALIDATE_MIN_SPINNER_MS - (Date.now() - startedAt))
      setTimeout(() => {
        if (requestId !== validateRequestId.current) return
        apply()
        setIsValidating(false)
      }, wait)
    }
    validateMutation.mutate(cleanedTableName, {
      onSuccess: (result) =>
        settle(() => {
          setValidated(result)
          // 제목 기본값은 파일 갈래가 파일명을 쓰는 것처럼 테이블 이름이다.
          setTitle(result.table_name)
        }),
      onError: (err) =>
        settle(() => {
          setValidated(null)
          setError(datamartErrorMessage(err))
        }),
    })
  }

  const submit = () => {
    if (!validated || isPending) return
    setError(null)
    registerMutation.mutate(
      {
        // 검증 응답의 이름을 보낸다. 서버가 등록 때 다시 검증한다.
        table_name: validated.table_name,
        // 비우면 서버가 테이블 이름을 쓴다.
        document_title: title.trim() || null,
        access_scope: accessScope,
        organization_code: orgCode || null,
      },
      {
        onSuccess: (result) => {
          toast.success(`'${result.document_title}' 데이터마트 테이블을 등록했습니다.`)
          onRegistered()
        },
        onError: (err) => {
          setError(datamartErrorMessage(err))
        },
      }
    )
  }

  return {
    tableName,
    setTableName,
    validated,
    title,
    setTitle,
    accessScope,
    setAccessScope,
    error,
    notice,
    validate,
    submit,
    reset,
    isValidating,
    isRegistering,
    isPending,
    canValidate: Boolean(cleanedTableName) && !isPending,
    canSubmit: Boolean(validated) && !isPending,
  }
}

export type DatamartRegisterForm = ReturnType<typeof useDatamartRegisterForm>

export function DatamartRegisterFields({ form }: { form: DatamartRegisterForm }) {
  const { validated, isPending } = form

  const handleTableNameKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    // 한글 조합 중 Enter 는 조합 확정이라 검증으로 넘기지 않는다.
    if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
      e.preventDefault()
      form.validate()
    }
  }

  return (
    <>
      <Field label="테이블 이름" required hint="데이터마트의 테이블 또는 뷰">
        <div className="flex gap-2">
          <Input
            value={form.tableName}
            onChange={(e) => form.setTableName(e.target.value)}
            onKeyDown={handleTableNameKeyDown}
            placeholder="예: tb_population_stats"
            maxLength={DATAMART_TABLE_NAME_MAX_LENGTH}
            disabled={isPending}
            aria-label="테이블 이름"
            className="min-w-0 flex-1 font-mono"
          />
          <Button
            type="button"
            variant="outline"
            onClick={form.validate}
            disabled={!form.canValidate}
          >
            {form.isValidating && <Loader2 className="mr-1 size-3.5 animate-spin" />}
            검증
          </Button>
        </div>
        {form.notice && <div className="text-ink-muted text-[11px]">{form.notice}</div>}
        {/* 서버 문구는 관리자에게 보여 주도록 작성되어 있다. 입력란 바로 아래에 둔다. */}
        {form.error && (
          <div role="alert" className="flex items-start gap-1.5 text-[11.5px] text-red-600">
            <AlertCircle className="mt-px size-3.5 shrink-0" strokeWidth={2} />
            {form.error}
          </div>
        )}
        {validated && !form.error && (
          <div role="status" className="text-success-text flex items-center gap-1.5 text-[11.5px]">
            <CheckCircle2 className="size-3.5 shrink-0" strokeWidth={2} />
            {DATAMART_VALIDATED_NOTICE}
          </div>
        )}
        {!validated && !form.error && !form.notice && (
          <div className="text-ink-faint text-[11px]">
            검증을 누르면 테이블이 있는지와 조회 권한을 확인합니다.
          </div>
        )}
      </Field>

      {validated && (
        <>
          <Field label="문서 제목">
            <Input
              value={form.title}
              onChange={(e) => form.setTitle(e.target.value)}
              placeholder="비우면 테이블 이름으로 등록됩니다"
              disabled={isPending}
              aria-label="문서 제목"
            />
          </Field>

          <div className="flex items-center gap-4">
            <span className="text-ink text-[12px] font-medium">공개 여부</span>
            {ACCESS_SCOPE_OPTIONS.map((option) => (
              <label
                key={option.value}
                className="text-ink-muted flex cursor-pointer items-center gap-1.5 text-[13px]"
              >
                <input
                  type="radio"
                  name="register-datamart-access-scope"
                  value={option.value}
                  checked={form.accessScope === option.value}
                  onChange={() => form.setAccessScope(option.value as AccessScope)}
                  disabled={isPending}
                  className="accent-brand size-3.5"
                />
                {option.label}
              </label>
            ))}
          </div>
        </>
      )}
    </>
  )
}
