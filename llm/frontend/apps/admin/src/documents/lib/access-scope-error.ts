import { isAxiosError } from 'axios'

/**
 * 공개 범위 변경 실패 문구.
 *
 * 서버 규칙(admin-api services/documents.py)
 *  - 409: 대화 첨부 문서·삭제된 문서는 변경 자체가 금지된다. 사용자가 고칠 수 없는 규칙이다.
 *  - 503: Qdrant 동기화가 completed가 아니거나 `matched_points == 0`이면 올라온다.
 *
 * 503 중 상당수는 장애가 아니라 **반영할 대상이 없는 경우**다. 청크가 0개인 문서는
 * Qdrant 포인트도 0개라 매칭이 0이 되고, 서버는 계약대로 503을 준다. 이때 "동기화 실패"라고만
 * 말하면 운영자가 Qdrant 장애로 읽는다. 그래서 청크 수로 두 경우를 가른다.
 *
 * DB는 예외 시 롤백되므로 실패해도 공개 범위는 서버 값 그대로다.
 */
export function accessScopeErrorMessage(error: unknown, chunkCount?: number): string {
  const status = isAxiosError(error) ? error.response?.status : undefined

  if (status === 409) {
    return '대화에 첨부된 문서이거나 삭제된 문서는 공개 범위를 변경할 수 없습니다.'
  }

  if (status === 503) {
    return chunkCount === 0
      ? '색인된 내용이 없어 공개 범위를 반영할 대상이 없습니다. 문서를 재색인한 뒤 다시 시도해 주세요.'
      : '검색 색인 동기화에 실패했습니다. 잠시 후 다시 시도해 주세요.'
  }

  return '공개 범위 변경에 실패했습니다.'
}
