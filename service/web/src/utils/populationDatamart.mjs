import { datamartError } from '../api/errors.mjs'
import { reportDashboardAccessError } from './dashboardEvents.mjs'
import { finiteDisplayNumber, formatDisplayNumber } from './displayNumber.mjs'
import { region, districtName, isRegionalDong } from './region.mjs'
export const RISK_BANDS = [
  { key: 'low', label: '저위험', min: 0, max: 19, range: '0~19', color: '#34d399' },
  { key: 'normal', label: '보통', min: 20, max: 39, range: '20~39', color: '#38bdf8' },
  { key: 'caution', label: '주의', min: 40, max: 59, range: '40~59', color: '#facc15' },
  { key: 'risk', label: '위험', min: 60, max: 79, range: '60~79', color: '#fb923c' },
  { key: 'high', label: '고위험', min: 80, max: 100, range: '80~100', color: '#f43f5e' },
]
export const FACTOR_LABELS = {
  yth_ppltn_rt: '청소년인구비율', youth_ppltn_rt: '청년인구비율', midage_ppltn_rt: '중장년인구비율',
  eldrly_ppltn_rt: '고령인구비율', nature_ppltn_icdc_rt: '자연인구증감률', scty_ppltn_icdc_rt: '사회적인구증감률',
  onepsn_hshd_rt: '1인가구비율', reg_frgnr_rt: '등록외국인비율', bzent_dnsty: '사업체밀도', prctr_rt: '종사자비율',
  apt_dlng_yn: '아파트거래여부', perarea_apt_trd_prc: '1㎡당아파트매매가격', pbtr_utztn_rt: '대중교통이용률',
  chldcare_infra: '보육인프라', edu_infra: '교육인프라', mdlcr_infra: '의료인프라', snctz_wlfar_infra: '노인복지인프라',
  leis_infra: '여가인프라', cult_sport_infra: '문화체육인프라', ppltn_reprd_strct: '인구 재생산 구조',
}
export function numeric(value) {
  return finiteDisplayNumber(value)
}
export function displayNumber(value, digits = 2) { return formatDisplayNumber(value, digits) }
export function displayShapScore(value) {
  const score = numeric(value)
  const formatted = displayNumber(score, 2)
  if (score == null || score <= 0) return formatted
  return formatted.startsWith('<') ? `<+${formatted.slice(1)}` : `+${formatted}`
}
export function factorDistributionOf(siguns = [], direction = '위험') {
  const field = direction === '위험' ? 'risk_lead_rnk1_fctr_nm' : 'risk_defns_rnk1_fctr_nm'
  const regions = new Map()
  for (const row of siguns) {
    const name = String(row.sigun_nm || row.name || '').trim()
    if (name && !regions.has(name)) regions.set(name, row)
  }
  const total = regions.size
  const groups = new Map()
  for (const [region, row] of regions) {
    const sourceName = String(row[field] ?? '').trim()
    const missing = !sourceName || sourceName === '-' || sourceName === '—'
    const key = missing ? 'missing' : sourceName.replace(/\s/g, '')
    const group = groups.get(key) || { key, name: missing ? '자료 없음' : sourceName, missing, members: [] }
    group.members.push(region)
    groups.set(key, group)
  }
  return { total, rows: [...groups.values()].map(group => ({ ...group,
    members: group.members.sort((a, b) => a.localeCompare(b, 'ko')),
    count: group.members.length, share: total ? 100 * group.members.length / total : null,
  })).sort((a, b) => Number(a.missing) - Number(b.missing) || b.count - a.count || a.name.localeCompare(b.name, 'ko')) }
}
export function regionKey(sigun, dong = '') {
  return `${String(sigun).trim()}|${String(dong).replace(/[.·\s]/g, '').replace(/제(?=\d)/g, '')}`
}
export function welfareDongCode(feature) {
  const code = String(feature?.properties?.adm_cd2 || '')
  // The existing risk boundary uses Daeso-myeon's code. The welfare mart uses Daeso-eup.
  if (!isRegionalDong(code)) return ''
  return code === '4377034000' ? '4377025600' : code
}
export function riskColor(score) {
  const n = numeric(score)
  return n == null || n < 0 || n > 100 ? '#64748b' : [...RISK_BANDS].reverse().find(b => n >= b.min)?.color || '#64748b'
}
export function factorsOf(record) {
  if (!record) return []
  return Object.entries(FACTOR_LABELS).flatMap(([key, name]) => {
    const contribution = numeric(record[`${key}_cndg_rt`])
    const shap = numeric(record[`${key}_shap_cndg_scr`])
    return contribution == null && shap == null ? [] : [{ key, name, contribution, shap, direction: shap == null ? null : shap > 0 ? '위험' : shap < 0 ? '방어' : '중립' }]
  }).sort((a, b) => b.contribution - a.contribution)
}
export function topFactorsOf(record, direction) {
  if (!record) return []
  const factors = factorsOf(record)
  const prefix = direction === '위험' ? 'risk_lead' : 'risk_defns'
  const normalize = value => String(value).replace(/\s/g, '')
  return [1, 2, 3].flatMap(rank => {
    const name = record[`${prefix}_rnk${rank}_fctr_nm`]
    if (!name || name === '-') return []
    const factor = factors.find(f => normalize(f.name) === normalize(name))
    return [{ ...(factor || { contribution: null, shap: null, direction }), key: `${prefix}-${rank}`, name }]
  })
}
// Preserve the supplied top-three order, then rank the remaining measured factors
// by unrounded SHAP magnitude (display percentages can contain rounding ties).
export function rankedFactorsOf(record, direction) {
  const normalize = value => String(value).replace(/\s/g, '')
  const leading = topFactorsOf(record, direction)
  const names = new Set(leading.map(f => normalize(f.name)))
  const remaining = factorsOf(record).filter(f => f.direction === direction && !names.has(normalize(f.name)))
    .sort((a, b) => Math.abs(b.shap) - Math.abs(a.shap))
  return [...leading, ...remaining]
}
export function annualChange(rows, year, field = 'sigun_avg_extsh_risk_scr') {
  const current = numeric(rows.find(row => Number(row.crtr_yr) === Number(year))?.[field])
  const previous = numeric(rows.find(row => Number(row.crtr_yr) === Number(year) - 1)?.[field])
  return current == null || previous == null ? null : current - previous
}
export function populationTrendSeries({ rows = [], provinceRows = [], sigunStatsRows = [], sigun = null, dong = null } = {}) {
  const province = sigun ? provinceRows : rows
  const series = sigun ? [{ label: dong ? `${sigun} ${dong}` : sigun, rows, field: 'extsh_risk_scr', color: '#38c4f0' }] : []
  if (dong) series.push({ label: `${sigun} 읍면동 평균`, rows: sigunStatsRows, field: 'emd_avg_extsh_risk_scr', color: '#facc15' })
  series.push({ label: dong ? `${region.shortName} 읍면동 평균` : `${region.shortName} ${region.districtLabel} 평균`, rows: province, field: dong ? 'emd_avg_extsh_risk_scr' : 'sigun_avg_extsh_risk_scr', color: sigun ? '#a78bfa' : '#38c4f0' })
  if (!sigun) series.push({ label: `${region.shortName} 읍면동 평균`, rows: province, field: 'emd_avg_extsh_risk_scr', color: '#facc15' })
  const present = series.filter(s => s.rows.some(row => numeric(row[s.field]) != null))
  const years = [...new Set(present.flatMap(s => s.rows.map(row => Number(row.crtr_yr))))].sort((a, b) => a - b)
  return { labels: years.map(String), datasets: present.map(s => ({ label: s.label,
    data: years.map(year => numeric(s.rows.find(row => Number(row.crtr_yr) === year)?.[s.field])),
    borderColor: s.color, backgroundColor: s.color, pointBackgroundColor: s.color,
    borderWidth: 2, fill: false, tension: .15, pointRadius: 3, spanGaps: false })) }
}
export function normalizePopulation(data, features = []) {
  const codeByKey = new Map(features.map(f => {
    const p = f.properties
    return [regionKey(districtName(p.sggnm), p.adm_nm.split(' ').at(-1)), p.adm_cd]
  }))
  const adapt = (row, dong) => ({ ...row, name: dong ? row.emd_nm : row.sigun_nm, score: numeric(row.extsh_risk_scr),
    code: dong ? codeByKey.get(regionKey(row.sigun_nm, row.emd_nm)) || `unmapped:${regionKey(row.sigun_nm, row.emd_nm)}` : row.sigun_nm })
  return { ...data, siguns: (data.siguns || []).map(r => adapt(r, false)), dongs: (data.dongs || []).map(r => adapt(r, true)) }
}
export function snapshotOf(rows = [], average = null) {
  const ordered = [...rows].sort((a, b) => (b.score ?? -1) - (a.score ?? -1) || a.name.localeCompare(b.name, 'ko'))
  const valid = ordered.filter(r => r.score != null)
  // Prefer the supplied summary; a missing summary remains missing.
  return { rows: ordered, avg: numeric(average), top: valid[0], bottom: valid.at(-1),
    highCount: valid.filter(r => r.score >= 80).length,
    dist: RISK_BANDS.map(b => ({ ...b, count: valid.filter(r => r.score >= b.min && r.score <= b.max).length })) }
}
export function clusterGroups(rows = [], allRows = rows) {
  const groups = new Map()
  for (const row of rows) {
    if (!row.clstr_type_nm) continue
    const group = groups.get(row.clstr_type_nm) || { name: row.clstr_type_nm, count: 0, average: numeric(row.clstr_avg_extsh_risk_scr), members: [] }
    group.count++
    group.members.push({ name: row.emd_nm || row.sigun_nm, sigun: row.sigun_nm, score: numeric(row.extsh_risk_scr) })
    groups.set(group.name, group)
  }
  return [...groups.values()].map(group => ({ ...group, totalCount: allRows.filter(row => row.clstr_type_nm === group.name).length,
    members: group.members.sort((a, b) => (b.score ?? -1) - (a.score ?? -1) || String(a.name).localeCompare(String(b.name), 'ko')) }))
    .sort((a, b) => (b.average ?? -1) - (a.average ?? -1))
}
export function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
}
export async function fetchPopulation(path, params, signal) {
  const query = new URLSearchParams(Object.entries(params || {}).filter(([, v]) => v != null && v !== ''))
  const url = `/api/datamart/population${path}.json`
  const response = await fetch(query.size ? url + '?' + query : url, { credentials: 'same-origin', signal, cache: 'no-store' })
  if (!response.ok) {
    reportDashboardAccessError(response.status, 'population')
    if (response.status === 404) {
      const error = new Error(`${region.name}의 해당 조건에 적재된 분석 자료가 없습니다.`)
      error.status = 404
      throw error
    }
    if (response.status !== 401 && response.status !== 403) throw await datamartError(response)
    const error = new Error(response.status === 401 ? '관리자 세션이 만료되었습니다. 관리자 페이지에서 다시 로그인해 주세요.' : response.status === 403 ? '인구소멸 분석을 조회할 권한이 없습니다.' : '인구소멸 데이터를 불러오지 못했습니다. 잠시 후 다시 조회해 주세요.')
    error.status = response.status
    throw error
  }
  return response.json()
}
