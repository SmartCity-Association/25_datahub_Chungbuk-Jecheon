// Collection, source publication cadence and portal import are distinct dates.
// Never substitute a mart generation month or browser fetch time for collection.
export function dataDate(value) {
  if (typeof value !== 'string') return null
  const match = /^(\d{4})[-.](\d{2})[-.](\d{2})(?:$|[T ])/u.exec(value.trim())
  if (!match) return null
  const [, year, month, day] = match
  const date = new Date(`${year}-${month}-${day}T00:00:00Z`)
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== `${year}-${month}-${day}`) return null
  return `${year}.${month}.${day}`
}

function providedText(value) {
  if (typeof value !== 'string') return null
  const text = value.trim()
  return !text || /^(?:—|-|미제공|미정|정보 없음|N\/?A)$/iu.test(text) ? null : text
}

export function observationPeriod(meta = {}, selectedPeriod) {
  const selected = providedText(selectedPeriod)
  if (selected) return selected
  // A mart generation month does not describe when the observations occurred.
  if (!['card_observation_month', 'observation_month', 'observation_year'].includes(meta?.periodKind)) return null
  const value = String(meta?.period ?? '')
  if (/^\d{4}$/.test(value)) return `${value}년`
  const match = /^(\d{4})[.-]?(0[1-9]|1[0-2])$/.exec(value)
  return match ? `${match[1]}.${match[2]}` : null
}

export function freshnessItems(meta = {}, updateCycle) {
  const cycle = [updateCycle, meta?.updateCycle]
    .map(providedText).find(Boolean)
  return [
    { label: '수집 시점', value: dataDate(meta?.collectedAt) },
    { label: '갱신주기', value: cycle || '약 분기 1회' },
    { label: '최종 반영일', value: dataDate(meta?.importedAt) },
  ].filter(item => item.value)
}
