export async function datamartError(response) {
  let payload
  try { payload = await response.json() } catch { /* Non-JSON gateway error. */ }
  const code = payload?.error?.code || payload?.code
  const messages = {
    DATAMART_NO_DATA: '아직 적재된 분석 결과가 없습니다.',
    DATAMART_NOT_CONFIGURED: '데이터마트 연결 설정이 필요합니다.',
    DATAMART_UNAVAILABLE: '데이터마트에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.',
  }
  const error = new Error(messages[code] || `데이터 조회에 실패했습니다. (HTTP ${response.status})`)
  error.status = response.status
  return error
}
