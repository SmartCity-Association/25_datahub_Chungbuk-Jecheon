// Display strings only: callers retain the original values for calculations,
// ranking, API requests and exports.
const formatters = new Map()
const countUnits = new Set(['명', '개', '개소', '대', '건', '동', '세대', '가구', '호', '면', '곳', '위', '원', '년'])

export function finiteDisplayNumber(value) {
  if (typeof value !== 'number' && typeof value !== 'string') return null
  if (typeof value === 'string' && !value.trim()) return null
  const number = Number(value)
  return Number.isFinite(number) ? number : null
}

export function formatDisplayNumber(value, digits = 2, { useGrouping = true, tiny = true, missing = '—' } = {}) {
  const number = finiteDisplayNumber(value)
  if (number === null) return missing
  const precision = Number.isInteger(digits) && digits >= 0 && digits <= 10 ? digits : 2
  const key = `${precision}:${useGrouping}`
  if (!formatters.has(key)) formatters.set(key, new Intl.NumberFormat('ko-KR', {
    minimumFractionDigits: precision, maximumFractionDigits: precision, useGrouping,
  }))
  const formatter = formatters.get(key)
  // A measured non-zero fraction must not become an apparent zero.
  const limit = 10 ** -precision
  if (tiny && precision > 0 && number !== 0 && Math.abs(number) < limit) {
    return number > 0 ? `<${formatter.format(limit)}` : `>-${formatter.format(limit)}`
  }
  const rounded = Number(number.toFixed(precision))
  return formatter.format(rounded === 0 ? 0 : number)
}

export const formatCount = value => formatDisplayNumber(value, 0)

export function formatMetricNumber(value, unit = '', options = {}) {
  const unitText = String(unit).trim()
  const count = (countUnits.has(unitText) || /^(?:개|명|건|대|곳)\s+/.test(unitText)) && !options.average && !options.indexed
  return formatDisplayNumber(value, options.digits ?? (count ? 0 : 2), {
    useGrouping: String(unit).trim() !== '년', ...options,
  })
}
