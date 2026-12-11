import { datamartError } from '../../../errors.mjs'
import { region } from '../../../../utils/region.mjs'
import { loadSigunBoundaries } from '../../../../utils/boundaries.js'
import { reportDashboardAccessError } from '../../../../utils/dashboardEvents.mjs'
const units = new Set(['C', 'S', 'E', 'H', 'G1', 'G5'])
// Source workbook IDs are contiguous; the catalog contract test checks these
// bounds against every catalog ID without importing JSON into the Node adapter.
const metricLimits = { map: 76, indicator: 164 }
const spatialFlags = ['synthetic', 'fabricated', 'interpolated', 'subdivided']
const hasDerivedGeometry = value => spatialFlags.some(flag => value?.[flag] === true)
const nonemptyString = value => typeof value === 'string' && value.trim().length > 0

function metricIdentity(value) {
  if (typeof value !== 'string') return null
  const match = /^(map|indicator)-(\d{3})(?:#([^#\s]+))?$/u.exec(value)
  if (!match || Number(match[2]) < 1 || Number(match[2]) > metricLimits[match[1]]) return null
  return { baseMetricId: `${match[1]}-${match[2]}`, itemId: match[3] }
}

function validateSpatialDefinitions(input, observations) {
  const used = new Set(observations.map(row => row.unitCode))
  for (const unitCode of ['E', 'H']) {
    if (!used.has(unitCode)) continue
    const definitions = Array.isArray(input.boundaryDefinitions) ? input.boundaryDefinitions.filter(item => item?.unitCode === unitCode) : []
    const definition = definitions[0]
    if (definitions.length !== 1 || definition.verified !== true || !nonemptyString(definition.version) || definition.boundaryType !== (unitCode === 'E' ? 'legal' : 'administrative')) throw new Error('읍면동 관측값에는 검증된 법정·행정 경계 구분과 버전이 필요합니다.')
  }
  for (const unitCode of ['G1', 'G5']) {
    if (!used.has(unitCode)) continue
    const definitions = Array.isArray(input.gridDefinitions) ? input.gridDefinitions.filter(item => item?.unitCode === unitCode) : []
    const definition = definitions[0]
    if (definitions.length !== 1 || definition.native !== true || definition.verified !== true || !nonemptyString(definition.version) || definition.sizeMeters !== (unitCode === 'G1' ? 1000 : 500) || hasDerivedGeometry(definition) || hasDerivedGeometry(input.provenance) || observations.some(row => row.unitCode === unitCode && hasDerivedGeometry(row))) throw new Error('격자 관측값에는 검증된 원천 격자 크기·버전이 필요하며 임의 분할·보간 자료는 사용할 수 없습니다.')
  }
}

export function validateSnapshot(input, mode) {
  if (!input || !['live', 'example'].includes(mode) || input.schemaVersion !== 1 || input.mode !== mode || !['ready', 'not-configured'].includes(input.status) || (mode === 'live' && input.provenance?.actualStatistics === false)) throw new Error('통계 응답의 버전 또는 데이터 구분이 올바르지 않습니다.')
  if (!Array.isArray(input.areas) || !Array.isArray(input.observations)) throw new Error('지역·관측값 목록이 필요합니다.')
  if (input.status === 'not-configured' && input.observations.length) throw new Error('미연결 응답에는 통계값을 포함할 수 없습니다.')
  const areas = new Set()
  for (const area of input.areas) {
    if (!area || typeof area !== 'object') throw new Error('지역 정보가 올바르지 않습니다.')
    const key = `${area.unitCode}:${area.id}`
    if (!nonemptyString(area.id) || !units.has(area.unitCode) || !nonemptyString(area.name) || areas.has(key)) throw new Error('지역 식별자 또는 공간단위가 올바르지 않습니다.')
    if (['C', 'S'].includes(area.unitCode) && !area.id.startsWith(region.provinceCode)) throw new Error('국토 통계의 지역 코드가 서비스 지역과 다릅니다.')
    areas.add(key)
  }
  if (input.metricItems !== undefined && !Array.isArray(input.metricItems)) throw new Error('세부항목 목록 형식이 올바르지 않습니다.')
  const metricItems = input.metricItems || [], itemIndex = new Map()
  for (const item of metricItems) {
    const identity = metricIdentity(item?.metricId)
    if (!identity || identity.itemId !== undefined || typeof item.id !== 'string' || !/^[^#\s]+$/u.test(item.id) || !nonemptyString(item.label)) throw new Error('세부항목의 지표·코드·이름을 확인해주세요.')
    const key = `${identity.baseMetricId}#${item.id}`
    if (itemIndex.has(key)) throw new Error('동일한 지표의 세부항목 코드가 중복되었습니다.')
    itemIndex.set(key, item)
  }
  const identities = new Set()
  const observations = input.observations.map(row => {
    const identity = metricIdentity(row?.metricId)
    if (!row || !identity || !nonemptyString(row.areaId) || !units.has(row.unitCode) || typeof row.period !== 'string' || !/^(?!0000)\d{4}(?:\.(0[1-9]|1[0-2]))?$/.test(row.period) || !['ok', 'suppressed', 'missing'].includes(row.status)) throw new Error('원천 항목·시점·보안 상태를 확인해주세요.')
    if (!areas.has(`${row.unitCode}:${row.areaId}`)) throw new Error('관측값에 대응하는 원천 지역 식별자가 없습니다.')
    const key = JSON.stringify([row.metricId, row.areaId, row.unitCode, row.period])
    if (identities.has(key)) throw new Error('동일한 지표·지역·공간단위·시점의 관측값이 중복되었습니다.')
    identities.add(key)
    const item = identity.itemId !== undefined ? itemIndex.get(row.metricId) : null
    if ((identity.itemId !== undefined && !item) || (row.baseMetricId !== undefined && row.baseMetricId !== identity.baseMetricId) || (row.itemId !== undefined && row.itemId !== identity.itemId) || (row.itemLabel !== undefined && row.itemLabel !== item?.label)) throw new Error('관측값의 세부항목이 등록된 코드·이름과 일치하지 않습니다.')
    const status = row.status === 'suppressed' || row.sec_yn === 'Y' ? 'suppressed' : row.status
    if (status === 'ok' && (typeof row.value !== 'number' || !Number.isFinite(row.value))) throw new Error('정상 관측값에는 유효한 숫자가 필요합니다.')
    const observation = { ...row, value: status === 'ok' ? row.value : null, status }
    if (item) Object.assign(observation, { baseMetricId: identity.baseMetricId, itemId: identity.itemId, itemLabel: item.label })
    return observation
  })
  validateSpatialDefinitions(input, observations)
  const index = new Map(), metricIndex = new Map(), periodSets = new Map(), unitIndex = new Map()
  observations.forEach(row => {
    const key = JSON.stringify([row.metricId, row.areaId, row.unitCode])
    if (!index.has(key)) index.set(key, [])
    index.get(key).push(row)
    const metricKey = JSON.stringify([row.metricId, row.unitCode])
    if (!metricIndex.has(metricKey)) { metricIndex.set(metricKey, []); periodSets.set(metricKey, new Set()) }
    metricIndex.get(metricKey).push(row)
    periodSets.get(metricKey).add(row.period)
    if (!unitIndex.has(row.metricId)) unitIndex.set(row.metricId, new Set())
    unitIndex.get(row.metricId).add(row.unitCode)
  })
  const periodIndex = new Map([...periodSets].map(([key, periods]) => [key, [...periods].sort()]))
  return { ...input, observations, observationIndex: index, metricObservationIndex: metricIndex, periodIndex, metricUnitIndex: unitIndex, metricItems }
}
async function json(url, signal) {
  const response = await fetch(url, { signal, credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } })
  if (!response.ok) { reportDashboardAccessError(response.status, 'land'); throw await datamartError(response) }
  if (!(response.headers.get('content-type') || '').includes('json')) throw new Error('통계 응답 형식이 JSON이 아닙니다.')
  return response.json()
}
export async function loadLandStatistics({ signal } = {}) {
  return validateSnapshot(await json('/api/datamart/land-statistics.json', signal), 'live')
}
export async function loadLandBoundaries() {
  const collection = await loadSigunBoundaries()
  return { ...collection, features: collection.features.map(f => ({
    ...f, properties: { ...f.properties, adm_cd: f.properties.sigun_cd },
  })) }
}
