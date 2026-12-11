import { isAxiosError } from 'axios'

/**
 * 데이터마트 검증·등록 실패 문구.
 *
 * 서버 규칙(admin-api services/documents.py 의 _datamart_http_error, register_datamart_table)
 *  - 422: 테이블 이름 형식 오류, 테이블 없음, 조회 권한 없음. 관리자가 입력을 고치면 풀린다.
 *  - 409: 같은 테이블이 이미 등록되어 있다.
 *  - 502: 데이터마트에 접속할 수 없다. 입력과 무관한 일시 장애다.
 *  - 503: 서버에 데이터마트 접속 정보가 없다. 기능 자체를 쓸 수 없다.
 *
 * 422·409 의 detail 은 서버가 관리자에게 보여 주려고 쓴 한국어 문구라 그대로 쓴다.
 * 다만 길이 초과처럼 FastAPI 검증이 먼저 막으면 detail 이 배열로 오므로 그때는 고정 문구를 쓴다.
 */
export function datamartErrorMessage(error: unknown): string {
  if (!isAxiosError(error)) return '데이터마트 요청에 실패했습니다.'

  const status = error.response?.status
  const detail = (error.response?.data as { detail?: unknown } | undefined)?.detail

  if (status === 422 || status === 409) {
    if (typeof detail === 'string' && detail.trim()) return detail
    return status === 409
      ? '이미 등록된 데이터마트 테이블입니다.'
      : '테이블 이름을 확인해 주세요.'
  }
  if (status === 502) {
    return '데이터마트에 일시적으로 접속할 수 없습니다. 잠시 후 다시 시도해 주세요.'
  }
  if (status === 503) {
    return '데이터마트 접속 정보가 설정되지 않아 이 기능을 사용할 수 없습니다. 시스템 관리자에게 문의해 주세요.'
  }
  return '데이터마트 요청에 실패했습니다.'
}
