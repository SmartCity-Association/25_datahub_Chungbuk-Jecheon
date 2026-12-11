import { region as areaProfile, isRegionalDong } from './region.mjs'
import { datamartError } from '../api/errors.mjs'
import { reportDashboardAccessError } from './dashboardEvents.mjs'
import { formatDisplayNumber } from './displayNumber.mjs'
// Customer datamart values retain their supplied period, code and measurement unit.
export const METRICS = [
	{ key: '집객', field: 'attract_scr', label: '집객 효율성', color: '#8B5CF6' },
	{ key: '운영', field: 'oper_scr', label: '상권 매출력', color: '#F59E0B' },
	{ key: '안정', field: 'stbl_scr', label: '점포 안정성', color: '#3B82F6' },
	{ key: '환경', field: 'env_scr', label: '환경 다양성', color: '#10B981' },
	{ key: '공간', field: 'spce_scr', label: '공간 경쟁력', color: '#EF4444' },
]
export const LIFECYCLES = [
	{ key: '활성', color: '#16A34A' }, { key: '성장', color: '#2563EB' },
	{ key: '안정', color: '#F59E0B' }, { key: '전환', color: '#DC2626' },
]
export const PERSONAS = [
	{ code: 'P1', name: '청년소비형', color: '#EF4444' },
	{ code: 'P2', name: '가족생활형', color: '#10B981' },
	{ code: 'P3', name: '시니어근린형', color: '#F59E0B' },
	{ code: 'P4', name: '직장인·중심상업형', color: '#3B82F6' },
	{ code: 'P5', name: '광역유입·관광형', color: '#06B6D4' },
	{ code: 'P6', name: '혼합균형형', color: '#8B5CF6' },
]
const sectorFields = ['ppltn_sect_scr', 'ecnm_sect_scr', 'infra_sect_scr', 'land_sect_scr']
// Retain the previous backend contract while PostgreSQL replaces the mart.
const isDatamartSource = source => ['mariadb', 'postgresql'].includes(source)

export function numberOrNull(value) {
	if (value === null || value === undefined || String(value).trim() === '') return null
	const number = Number(value)
	return Number.isFinite(number) ? number : null
}
export function round(value, places = 2) {
	return value === null ? null : Number(value.toFixed(places))
}
export function formatNumber(value, places = 2) {
	return formatDisplayNumber(value, places)
}
export function formatPeriod(value) {
	return /^\d{6}$/.test(String(value)) ? `${String(value).slice(0, 4)}년 ${Number(String(value).slice(4))}월` : '기준월 미제공'
}
export function lifecycleColor(value) { return LIFECYCLES.find(item => item.key === value)?.color || '#94A3B8' }
export function escapeHtml(value) {
	return String(value ?? '').replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character]))
}
export function scoreWidth(value) { return `${Math.max(0, Math.min(100, numberOrNull(value) ?? 0))}%` }

// The customer analysis uses the elevated Daeso-eup code; the bundled boundary is the preceding Daeso-myeon geometry.
export function commerceBoundaryCode(feature) {
	const code = String(feature.properties?.adm_cd2 || '')
	return code === '4377034000' ? '4377025600' : code
}

export function normalizeCommerceBundle(payload) {
	if (!isDatamartSource(payload?.meta?.source) || !/^\d{6}$/.test(String(payload.meta.period)) || !Array.isArray(payload.regions) || !payload.regions.length || !Array.isArray(payload.industries)) {
		throw new Error('상권 데이터마트 응답을 확인할 수 없습니다.')
	}
	const period = String(payload.meta.period)
	const regions = payload.regions.filter(row => String(row.crtr_ym) === period).map(row => ({
		...row, code: String(row.mois_dong_cd), name: row.dong_nm,
		sgg: row.sigun_nm, sgg_cd: String(row.sigun_cd), lc: row.lifecycle_nm,
		persona: String(row.persona_nm ?? '').replace(/^P\d_/, ''),
		종합: numberOrNull(row.cmrcldstrct_vtlty_snths_idx),
		...Object.fromEntries(sectorFields.map(field => [field, numberOrNull(row[field])])),
		...Object.fromEntries(METRICS.map(metric => [metric.key, numberOrNull(row[metric.field])])),
	}))
	if (!regions.length || regions.some(row => !isRegionalDong(row.code)) || new Set(regions.map(row => row.code)).size !== regions.length) {
		throw new Error('상권 행정동 코드 또는 기준월이 일치하지 않습니다.')
	}
	return { meta: { ...payload.meta, period }, regions, industries: payload.industries.filter(row => String(row.crtr_ym) === period) }
}

export function scopeRegions(regions, scope = 'ALL', dong = null) {
	return regions.filter(row => dong ? row.code === dong : scope === 'ALL' || row.sgg_cd === scope)
}
export function averageScore(rows, key) {
	const values = rows.map(row => numberOrNull(row[key])).filter(value => value !== null)
	return values.length ? round(values.reduce((sum, value) => sum + value, 0) / values.length) : null
}
export function sigunSummaries(regions) {
	const groups = Object.groupBy ? Object.groupBy(regions, row => row.sgg_cd) : regions.reduce((result, row) => {
		(result[row.sgg_cd] ||= []).push(row); return result
	}, {})
	return Object.fromEntries(Object.entries(groups).map(([code, rows]) => [code, {
		name: rows[0].sgg, dong_count: rows.length,
		...Object.fromEntries(['종합', ...sectorFields, ...METRICS.map(metric => metric.key)].map(key => [key, averageScore(rows, key)])),
	}]))
}
export function classificationCounts(rows, field, definitions) {
	return definitions.map(item => ({ ...item, count: rows.filter(row => row[field] === (item.key || item.name)).length }))
}

// An opportunity is a supplied dong × industry classification. Never infer one from an aggregate index.
export function opportunityCases(bundle, scope = 'ALL', dong = null) {
	const regions = new Map(scopeRegions(bundle.regions, scope, dong).map(row => [row.code, row]))
	return bundle.industries.filter(row => regions.has(String(row.mois_dong_cd)) && row.dmdoppty_yn === 'Y' && numberOrNull(row.potntl_dmd_idx) !== null)
		.map(row => ({
			key: `${row.mois_dong_cd}:${row.ksic_sclsf_cd}`, ksic: String(row.ksic_sclsf_cd), name: row.ksic_sclsf_nm,
			region: `${regions.get(String(row.mois_dong_cd)).sgg} ${regions.get(String(row.mois_dong_cd)).name}`,
			score: round(numberOrNull(row.potntl_dmd_idx)), rawScore: numberOrNull(row.potntl_dmd_idx),
		}))
		.sort((a, b) => b.rawScore - a.rawScore || a.key.localeCompare(b.key)).slice(0, 5)
}

// The diagnosis ranks industries by their mean across the selected scope.
// Opportunity badges mean at least one supplied observation is classified Y.
export function potentialDemandCases(bundle, scope = 'ALL', dong = null) {
	const regions = new Map(scopeRegions(bundle.regions, scope, dong).map(row => [row.code, row]))
	const groups = new Map()
	for (const row of bundle.industries) {
		const value = numberOrNull(row.potntl_dmd_idx)
		if (!regions.has(String(row.mois_dong_cd)) || String(row.crtr_ym) !== bundle.meta.period || value === null) continue
		const key = String(row.ksic_sclsf_cd)
		const group = groups.get(key) || { key, ksic: key, name: row.ksic_sclsf_nm, observations: new Map() }
		group.observations.set(String(row.mois_dong_cd), { value, opportunity: row.dmdoppty_yn === 'Y' })
		groups.set(key, group)
	}
	const minCount = dong ? 1 : Math.max(1, Math.min(10, Math.floor(regions.size / 3)))
	const selected = dong ? regions.get(dong) : null
	const region = selected ? `${selected.sgg} ${selected.name}` : scope === 'ALL' ? `${areaProfile.name} 전체` : [...regions.values()][0]?.sgg || ''
	return [...groups.values()].filter(group => group.observations.size >= minCount)
		.map(({ observations, ...group }) => {
			const values = [...observations.values()]
			const rawScore = values.reduce((sum, row) => sum + row.value, 0) / values.length
			return { ...group, region, rawScore, score: round(rawScore), sampleCount: values.length, opportunity: values.some(row => row.opportunity) }
		})
		.sort((a, b) => b.rawScore - a.rawScore || a.key.localeCompare(b.key)).slice(0, 10)
}

export const COMMERCE_SCORE_BANDS = [
	{ upper: 40, label: '40 미만', color: '#a9cdf0' }, { upper: 45, label: '40–45', color: '#78aae0' },
	{ upper: 50, label: '45–50', color: '#4f8bcf' }, { upper: 55, label: '50–55', color: '#336fb8' },
	{ upper: 60, label: '55–60', color: '#22569b' }, { upper: Infinity, label: '60 이상', color: '#163f78' },
]
export function commerceScoreColor(value) {
	const score = numberOrNull(value)
	return score === null ? '#263b4b' : (COMMERCE_SCORE_BANDS.find(band => score < band.upper) || COMMERCE_SCORE_BANDS.at(-1)).color
}

// Null values remain unavailable. Ratios use same-scope numerator/denominator sums.
export function sumField(rows, field) {
	const values = rows.map(row => numberOrNull(row[field]))
	return !values.length || values.some(value => value === null) ? null : values.reduce((sum, value) => sum + value, 0)
}
export function ratioFields(rows, numerator, denominator) {
	const total = sumField(rows, denominator)
	const value = sumField(rows, numerator)
	return total !== null && total > 0 && value !== null ? round(value / total * 100) : null
}

export function distributionSeries(rows, type, divisor = 1) {
	const items = new Map()
	for (const row of rows.filter(item => item.dstb_type_cd === type)) {
		const code = String(row.dstb_artcl_cd)
		const value = numberOrNull(row.dstb_nvl)
		const previous = items.get(code)
		items.set(code, {
			code, name: row.artcl_nm || code, order: Math.min(previous?.order ?? Infinity, numberOrNull(row.indct_seq) ?? Infinity),
			value: value === null || previous?.value === null ? null : (previous?.value ?? 0) + value,
		})
	}
	return [...items.values()].sort((a, b) => a.order - b.order || a.code.localeCompare(b.code, 'ko')).map(row => ({ ...row, value: row.value === null ? null : row.value / divisor }))
}
export function distributionRowsForPeriod(payload, period) {
	if (String(payload?.meta?.period) !== period || !Array.isArray(payload?.rows) || payload.rows.some(row => row.source_table
		? row.dstb_type_cd !== 'fac_cnt' || !['bus', 'rail', 'terminal', 'parking', 'sports'].includes(row.dstb_artcl_cd) || !matchesCommonFacilityPeriod(row, payload.meta)
		: String(row.crtr_ym) !== period)) {
		throw new Error('분포 자료의 기준월이 일치하지 않습니다.')
	}
	return payload.rows
}
export function pairedSeries(first, second, labels) {
	const codes = [...new Set([...first, ...second].map(item => item.code))]
	const a = new Map(first.map(item => [item.code, item])); const b = new Map(second.map(item => [item.code, item]))
	codes.sort((x, y) => (a.get(x)?.order ?? b.get(x)?.order) - (a.get(y)?.order ?? b.get(y)?.order) || x.localeCompare(y))
	return {
		labels: codes.map(code => a.get(code)?.name ?? b.get(code)?.name),
		datasets: [a, b].map((map, index) => ({ label: labels[index], data: codes.map(code => map.get(code)?.value ?? null) })),
	}
}
export function industrySeries(rows, level, field) {
	const groups = new Map()
	for (const row of rows) {
		const code = String(row[`ksic_${level}_cd`])
		const previous = groups.get(code)
		const value = numberOrNull(row[field])
		groups.set(code, { name: row[`ksic_${level}_nm`], value: value === null || previous?.value === null ? null : (previous?.value || 0) + value })
	}
	return [...groups.values()].sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) || a.name.localeCompare(b.name, 'ko'))
}

const CHART_COLORS = ['#377dff', '#24d3b5', '#45b6f1', '#79cded', '#a6deee', '#66ced6', '#cbd5e1', '#94a3b8']
function barChart(items, label, { divisor = 1, horizontal = false } = {}) {
	return { type: 'bar', data: {
		labels: items.map(item => item.name),
		datasets: [{ label, data: items.map(item => item.value === null ? null : round(item.value / divisor, 4)), backgroundColor: items.map((_, index) => CHART_COLORS[index % CHART_COLORS.length]), borderRadius: 3 }],
	}, options: { ...(horizontal ? { indexAxis: 'y' } : {}), plugins: { legend: { display: false } } } }
}
function pairChart(series, type = 'bar', stacked = false) {
	return { type, data: { ...series, datasets: series.datasets.map((dataset, index) => ({
		...dataset, data: dataset.data.map(value => value === null ? null : round(value, 4)),
		borderColor: CHART_COLORS[index], backgroundColor: CHART_COLORS[index], borderRadius: 3, pointRadius: 2,
	})) }, options: { scales: { x: { stacked }, y: { stacked } } } }
}

export function buildCommerceTrends(rows, industries) {
	const total = distributionSeries(rows, 'card_month', 1e8)
	const outer = distributionSeries(rows, 'card_month_outer', 1e8)
	const outerByCode = new Map(outer.map(row => [row.code, row.value]))
	const inner = total.map(row => {
		const outside = outerByCode.get(row.code)
		return { ...row, value: row.value !== null && outside !== null && outside !== undefined && outside <= row.value ? row.value - outside : null }
	})
	const monthly = pairedSeries(inner, outer, ['내지인', '외지인'])
	monthly.labels = monthly.labels.map(label => /^\d{6}$/.test(label) ? `${label.slice(0, 4)}.${label.slice(4)}` : label)
	const livingMonthly = pairedSeries(distributionSeries(rows, 'lp_month_wd', 1e4), distributionSeries(rows, 'lp_month_we', 1e4), ['평일 평균', '주말 평균'])
	livingMonthly.labels = livingMonthly.labels.map(label => /^\d{6}$/.test(label) ? `${label.slice(0, 4)}.${label.slice(4)}` : label)
	const genderNames = { M: '남성', F: '여성', ETC: '기타' }
	return {
		card: {
			monthly: pairChart(monthly, 'bar', true),
			category: barChart(industrySeries(industries, 'sclsf', 'crcd_use_amt'), '업종별 분석기간 매출', { divisor: 1e8 }),
			gender: barChart(distributionSeries(rows, 'card_gender', 1e8).map(row => ({ ...row, name: genderNames[row.code] || row.name })), '성별 분석기간 매출'),
			age: barChart(distributionSeries(rows, 'card_age', 1e8), '연령대별 분석기간 매출'),
			weekday: barChart(distributionSeries(rows, 'card_wkday', 1e8), '요일별 분석기간 매출'),
		},
		population: {
			monthly: pairChart(livingMonthly),
			hourly: pairChart(pairedSeries(distributionSeries(rows, 'lp_hour_wd', 1e4), distributionSeries(rows, 'lp_hour_we', 1e4), ['평일 평균', '주말 평균']), 'line'),
			purpose: barChart(distributionSeries(rows, 'mv_purpose', 1e4), '이동 목적별 유입 인구'),
			origin: barChart(distributionSeries(rows, 'mv_origin', 1e4).sort((a, b) => (b.value ?? 0) - (a.value ?? 0)).slice(0, 10), `출발 ${areaProfile.districtLabel} Top 10`),
		},
		stores: {
			major: barChart(industrySeries(industries, 'lclsf', 'sply_stor_cnt'), 'KSIC 연계 영업점포', { horizontal: true }),
			middle: barChart(industrySeries(industries, 'mclsf', 'sply_stor_cnt'), 'KSIC 연계 영업점포', { horizontal: true }),
			minor: barChart(industrySeries(industries, 'sclsf', 'sply_stor_cnt'), 'KSIC 연계 영업점포', { horizontal: true }),
			openClose: pairChart(pairedSeries(distributionSeries(rows, 'store_open_year'), distributionSeries(rows, 'store_close_year'), ['개업', '폐업'])),
			period: barChart(distributionSeries(rows, 'store_oper_bin'), '영업기간별 점포'),
		},
	}
}

function matchesCommonFacilityPeriod(row, meta) {
	const commonSource = meta?.commonFacilitySource
	const commonPeriod = String(meta?.commonFacilityPeriod ?? '')
	return typeof commonSource === 'string' && commonSource.length > 0 && row.source_table === commonSource && /^\d{6}$/.test(commonPeriod) && String(row.crtr_ym) === commonPeriod
}
export function normalizeFacilities(rows, regions, period, meta = {}) {
	const byCode = new Map(regions.map(row => [row.code, row]))
	return rows.filter(row => {
		// Shared facilities retain their own source month, independent of card sales.
		const matchingPeriod = row.source_table
			? matchesCommonFacilityPeriod(row, meta)
			: String(row.crtr_ym) === period
		return matchingPeriod && row.coord_vld_yn === 'Y'
	}).map(row => {
		const lat = numberOrNull(row.lat); const lng = numberOrNull(row.lot)
		if (lat === null || lng === null || lat < -90 || lat > 90 || lng < -180 || lng > 180 || !lat || !lng) return null
		const region = byCode.get(String(row.mois_dong_cd))
		return { key: row.fclt_id, name: row.fclt_nm || '시설명 미제공', type: row.fclt_type_cd, typeName: row.fclt_type_nm, group: row.fclt_group_nm,
			typeKind: row.fclt_knd_nm || row.fclt_type_nm, sourcePeriod: String(row.crtr_ym), sourceTable: row.source_table || null,
			dongCode: String(row.mois_dong_cd), sigunCode: String(row.sigun_cd), region: region ? `${region.sgg} ${region.name}` : '소재 행정동 미연결',
			center: { lat, lng }, isFacility: true }
	}).filter(Boolean)
}

export async function requestCommerceData(resource, { params = {}, signal } = {}) {
	const base = '/api/datamart'
	const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== null && value !== undefined && value !== ''))
	const search = query.toString()
	const controller = new AbortController()
	const abort = () => controller.abort()
	if (signal?.aborted) abort()
	signal?.addEventListener('abort', abort, { once: true })
	const timer = setTimeout(abort, 30000)
	try {
		const response = await fetch(`${base}/${resource}.json${search ? `?${search}` : ''}`, { signal: controller.signal, cache: 'no-store', headers: { Accept: 'application/json' }, credentials: 'same-origin' })
		if (!response.ok) { reportDashboardAccessError(response.status, 'commerce'); throw await datamartError(response) }
		const payload = await response.json()
		if (!isDatamartSource(payload?.meta?.source)) throw new Error('상권 데이터마트 연결을 확인해 주세요.')
		return payload
	} catch (cause) {
		if (controller.signal.aborted && !signal?.aborted) throw new Error('상권 데이터 응답이 지연되고 있습니다. 다시 시도해 주세요.')
		throw cause
	} finally {
		clearTimeout(timer)
		signal?.removeEventListener('abort', abort)
	}
}
