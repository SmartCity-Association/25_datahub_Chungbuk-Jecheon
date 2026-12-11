// Source observations stay separate from display calculations. These helpers do
// not aggregate regions, fill future values, or infer suppressed observations.
const isNumber = value => typeof value === 'number' && Number.isFinite(value)
const emptyObservation = () => ({ value: null, status: 'missing', period: null })

function periodKey(period) {
  if (typeof period !== 'string') return null
  const match = /^(\d{4})(?:\.(0[1-9]|1[0-2]))?$/.exec(period)
  if (!match || Number(match[1]) === 0) return null
  return Number(match[1]) * 13 + Number(match[2] || 0)
}

/** Return only a safe display value, its status and its original source period. */
export function normalizeObservation(observation) {
  if (!observation || periodKey(observation.period) === null) return emptyObservation()
  const period = observation.period
  if (observation.status === 'suppressed' || observation.sec_yn === 'Y') return { value: null, status: 'suppressed', period }
  if ((observation.status !== undefined && observation.status !== 'ok') || !isNumber(observation.value)) return { value: null, status: 'missing', period }
  return { value: observation.value, status: 'ok', period }
}

/** Available source periods; suppressed observations still establish a period. */
export function periodsFor(dataset, metricId, unitCode) {
  if (dataset?.periodIndex) return [...(dataset.periodIndex.get(JSON.stringify([metricId, unitCode])) || [])]
  return [...new Set(observationsFor(dataset, metricId, unitCode)
    .filter(row => periodKey(row.period) !== null)
    .map(row => row.period))].sort((a, b) => periodKey(a) - periodKey(b))
}

export function observationsFor(dataset, metricId, unitCode) {
  return dataset?.metricObservationIndex?.get(JSON.stringify([metricId, unitCode])) || (dataset?.metricObservationIndex ? [] : (dataset?.observations || []).filter(row => row.metricId === metricId && row.unitCode === unitCode))
}

export function unitsFor(dataset, metricId) {
  return dataset?.metricUnitIndex ? [...(dataset.metricUnitIndex.get(metricId) || [])] : [...new Set((dataset?.observations || []).filter(row => row.metricId === metricId).map(row => row.unitCode))]
}

/** A year period precedes month periods in that year; future periods never win. */
export function latestPeriod(periods, selected) {
  const limit = selected === undefined || selected === null ? Infinity : periodKey(selected)
  if (limit === null) return null
  let latest = null
  for (const period of periods || []) {
    const key = periodKey(period)
    if (key !== null && key <= limit && (latest === null || key > periodKey(latest))) latest = period
  }
  return latest
}

export function observationAt(dataset, metricId, areaId, unitCode, selected, { nearest = true } = {}) {
  const rows = dataset?.observationIndex?.get(JSON.stringify([metricId, areaId, unitCode])) || (dataset?.observationIndex ? [] : (dataset?.observations || []).filter(row => row.metricId === metricId && row.areaId === areaId && row.unitCode === unitCode))
  const period = nearest ? latestPeriod(rows.map(row => row.period), selected) : selected
  if (periodKey(period) === null) return emptyObservation()
  const matches = rows.filter(row => row.period === period).map(normalizeObservation)
  if (!matches.length) return emptyObservation()
  // Invalid duplicate records cannot bypass a source's suppression flag.
  const suppressed = matches.find(row => row.status === 'suppressed')
  if (suppressed) return suppressed
  const first = matches[0]
  if (matches.some(row => row.status !== first.status || row.value !== first.value)) return { value: null, status: 'missing', period }
  return first
}

function quantile(sorted, ratio) {
  const index = (sorted.length - 1) * ratio
  const lower = Math.floor(index)
  const fraction = index - lower
  return sorted[lower] * (1 - fraction) + sorted[Math.min(lower + 1, sorted.length - 1)] * fraction
}

/** Pass all source periods for the same metric and unit to keep map colors fixed. */
export function fixedBreaks(values, method = 'quantile') {
  const sorted = (values || []).filter(isNumber).slice().sort((a, b) => a - b)
  if (!sorted.length) return []
  if (!['quantile', 'equal', 'log'].includes(method)) throw new RangeError('Unknown classification method')
  const min = sorted[0], max = sorted[sorted.length - 1]
  const log = value => Math.sign(value) * Math.log1p(Math.abs(value))
  const unlog = value => Math.sign(value) * Math.expm1(Math.abs(value))
  return [1, 2, 3, 4].map(step => {
    const ratio = step / 5
    if (method === 'quantile') return quantile(sorted, ratio)
    if (method === 'log') return unlog(log(min) * (1 - ratio) + log(max) * ratio)
    return min * (1 - ratio) + max * ratio
  })
}

/** Thresholds are upper-inclusive, including tied observations. */
export function binIndex(value, breaks) {
  if (!isNumber(value) || !Array.isArray(breaks) || breaks.length !== 4 || breaks.some((limit, index) => !isNumber(limit) || (index > 0 && limit < breaks[index - 1]))) return -1
  const index = breaks.findIndex(limit => value <= limit)
  return index < 0 ? 4 : index
}

/** SQL RANK semantics: ties consume positions, so 1, 1, 3 is intentional. */
export function rankedRows(rows, { ascending = false } = {}) {
  const sorted = (rows || []).filter(row => isNumber(row.value) && (row.status === undefined || row.status === 'ok'))
    .slice().sort((a, b) => ascending ? a.value - b.value : b.value - a.value)
  let rank = 0
  return sorted.map((row, index) => {
    if (index === 0 || row.value !== sorted[index - 1].value) rank = index + 1
    return { ...row, rank }
  })
}

/** Conditions: {metricId, unitCode, operator:'gte'|'lte', value:number}. */
export function matchesConditions(dataset, areaId, unitCode, period, conditions) {
  if (!Array.isArray(conditions) || conditions.length > 3) return false
  return conditions.every(condition => {
    if (!condition || condition.unitCode !== unitCode || !condition.metricId || !isNumber(condition.value) || !['gte', 'lte'].includes(condition.operator)) return false
    const observation = observationAt(dataset, condition.metricId, areaId, unitCode, period)
    if (observation.status !== 'ok') return false
    return condition.operator === 'gte' ? observation.value >= condition.value : observation.value <= condition.value
  })
}

/** Keep gaps as gaps. An absent/zero first point cannot define an index base. */
export function indexedSeries(points) {
  const rows = Array.isArray(points) ? points : []
  const valid = point => point && isNumber(point.value) && (point.status === undefined || point.status === 'ok')
  const first = rows[0]
  const base = valid(first) && first.value !== 0 ? first.value : null
  return rows.map(point => {
    const indexed = base !== null && valid(point) ? point.value / base * 100 : null
    return { ...point, value: isNumber(indexed) ? indexed : null }
  })
}

function csvCell(value) {
  if (value === null || value === undefined || (typeof value === 'number' && !Number.isFinite(value))) return ''
  let text = String(value)
  // Numeric negatives are data. Formula-like strings, including leading
  // whitespace/control characters, are literal text in spreadsheet programs.
  // eslint-disable-next-line no-control-regex -- intentionally detect spreadsheet formula prefixes after control characters
  if (typeof value === 'string' && (/^[\s\u0000-\u001f\uFEFF]*[=+\-@]/u.test(text) || /^[\t\r\n]/.test(text))) text = "'" + text
  return /[",\r\n]/.test(text) ? '"' + text.replaceAll('"', '""') + '"' : text
}

/** Array rows or object rows keyed by a header string/{key,label} are supported. */
export function makeCsv({ headers = [], rows = [], notes = [] } = {}) {
  const columns = headers.map(header => typeof header === 'object' && header !== null ? header : { key: header, label: header })
  const records = [columns.map(column => column.label ?? column.key)]
  for (const row of rows) records.push(Array.isArray(row) ? row : columns.map(column => row?.[column.key]))
  for (const note of Array.isArray(notes) ? notes : [notes]) records.push(Array.isArray(note) ? note : [note])
  return '\uFEFF' + records.map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n'
}
