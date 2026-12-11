/**
 * 날짜/시각 표시 포맷.
 *
 * `toLocaleString()`을 인자 없이 쓰면 서버(Node ICU 기본 en-US)와 브라우저(ko-KR)의 결과가 달라
 * hydration mismatch 경고가 난다. 로케일과 타임존을 항상 고정해 양쪽 결과를 같게 만든다.
 */
const LOCALE = 'ko-KR'
const TIME_ZONE = 'Asia/Seoul'

/** ISO 문자열/Date를 "2026. 9. 3. 오후 12:51:54" 형태로 만든다. 값이 없거나 잘못되면 '-'. */
export function formatDateTime(value: string | number | Date | null | undefined): string {
  if (value === null || value === undefined || value === '') return '-'
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return '-'
  return date.toLocaleString(LOCALE, { timeZone: TIME_ZONE })
}

/** 날짜만 필요한 곳. "2026. 9. 3." */
export function formatDate(value: string | number | Date | null | undefined): string {
  if (value === null || value === undefined || value === '') return '-'
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return '-'
  return date.toLocaleDateString(LOCALE, { timeZone: TIME_ZONE })
}

/**
 * 채팅 이력 한 줄에 붙는 시각. 오늘이면 `HH:MM`, 그 외에는 `MM-DD`.
 * "오늘"의 기준도 KST 고정이라 브라우저 타임존과 무관하게 같은 값이 나온다.
 */
export function formatHistoryTimestamp(value: string | number | Date | null | undefined): string {
  if (value === null || value === undefined || value === '') return ''
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  // en-CA 는 YYYY-MM-DD 로 찍혀 날짜 비교와 MM-DD 추출을 함께 쓸 수 있다.
  const ymd = new Intl.DateTimeFormat('en-CA', {
    timeZone: TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  })
  const target = ymd.format(date)
  if (target !== ymd.format(new Date())) return target.slice(5)
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: TIME_ZONE,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}
