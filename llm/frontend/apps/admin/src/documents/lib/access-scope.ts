import { ACCESS_SCOPE_LABELS } from '@/enums/document-options-enum'

import type { AccessScope } from '../types'

/** 값이 없거나 빈 문자열이면 null. 서버는 open|close 문자열 하나만 준다. */
export function toAccessScope(value: string | null | undefined): string | null {
  return value || null
}

/** 표시용 라벨. 계약 밖의 값이 오면 원문을 그대로 노출한다. */
export function accessScopeLabel(value: string | null | undefined): string {
  const scope = toAccessScope(value)
  if (!scope) return '-'
  return ACCESS_SCOPE_LABELS[scope as AccessScope] ?? scope
}

/** 편집 컨트롤의 초기값. open이 아니면(미설정 포함) 서버 기본값과 같은 close로 본다. */
export function toEditableAccessScope(value: string | null | undefined): AccessScope {
  return toAccessScope(value) === 'open' ? 'open' : 'close'
}
