import { region, provinceLabel, shortAreaName, isRegionalDong } from './region.mjs'
// The delivered mart contains T-scores, not probabilities. Keep source results and
// missing values intact; custom weights only produce an explicitly labelled reference.
export const SETTLEMENT_FIELDS = {
	pop: ['ppltn_sect', '인구'], econ: ['ecnm_sect', '경제'], house: ['hous_sect', '주거'],
	land: ['land_sect', '토지'], traffic: ['trfc_infra_sect', '교통 인프라'],
	edu: ['edu_infra_sect', '교육 인프라'], health: ['pbhlth_mdlcr_sect', '보건·의료'],
	nature: ['nature_hlth_sect', '자연·건강'],
}
const keys = Object.keys(SETTLEMENT_FIELDS)
const scenarioOrder = ['industry', 'childcare', 'senior', 'rural', 'vitality', 'balanced', 'equal']
const excludedKeys = { housing: 'house', transport: 'traffic' }
export const SETTLEMENT_PERIOD_NOTE = '마트 생성월이며 입력자료별 관측월과 다를 수 있습니다.'
export const SETTLEMENT_REFERENCE_NOTE = '사용자 참고 지수: 제공된 부문 T점수의 가중평균입니다. 결측·제외 부문을 빼고 가중치를 재환산하며, 원본 종합지수의 산출 모형을 재현한 값이 아닙니다.'
// The delivered 202610 rows use Daeso-eup's new code. The bundled boundary
// predates its 2026-03-25 promotion. Retain the old geometry explicitly; this is
// not a claim that the supplied geometry is the current legal boundary.
// Promotion ordinance: https://www.elis.go.kr/allalr/selectAlrBdtOne?alrNo=43770122224243&histNo=001
const DAESO_BOUNDARY = { previous: '4377034000', current: '4377025600' }
export const SETTLEMENT_SCORE_BANDS = [
	{ min: 60, label: '60 이상', color: '#8cf3ee' },
	{ min: 55, label: '55~60', color: '#3fd2dc' },
	{ min: 50, label: '50~55', color: '#1fa3c4' },
	{ min: 45, label: '45~50', color: '#1479a0' },
	{ min: 40, label: '40~45', color: '#175a74' },
	{ min: -Infinity, label: '40 미만', color: '#173a52' },
]
export function settlementScoreColor(score) {
	return score == null ? '#263b4b' : SETTLEMENT_SCORE_BANDS.find(band => score >= band.min)?.color || '#263b4b'
}
export function settlementNumber(value) {
	if (value == null || String(value).trim() === '') return null
	const number = Number(value)
	return Number.isFinite(number) ? number : null
}
function sumProvided(row, columns) {
	const values = columns.map(column => settlementNumber(row?.[column]))
	return values.some(value => value == null) ? null : values.reduce((a, b) => a + b, 0)
}
export const SETTLEMENT_DETAIL_FIELDS = [
	{ key: 'buildingAge', label: '평균 건물연령', unit: '년', digits: 2 },
	{ key: 'apartment', label: '공동주택 인허가', unit: '세대', digits: 0 },
	{ key: 'farmland', label: '농림지역 비율', unit: '%', digits: 2 },
	{ key: 'cardSpending', label: '월평균 카드소비', unit: '억원', digits: 2 },
	{ key: 'livingPopulation', label: '생활인구 월평균', unit: '명', digits: 2 },
	{ key: 'infantShare', label: '영유아 인구 비율', unit: '%', digits: 2 },
	{ key: 'youthShare', label: '청년 인구 비율', unit: '%', digits: 2 },
	{ key: 'elderlyShare', label: '고령 인구 비율', unit: '%', digits: 2 },
	{ key: 'businesses', label: '사업체 수', unit: '개', digits: 0 },
	{ key: 'employees', label: '종사자 수', unit: '명', digits: 0 },
]
function infrastructureValues(raw = {}) {
	const n = key => settlementNumber(raw[key])
	const share = key => n(key) == null || !n('respop_ppltn_cnt') ? null : n(key) / n('respop_ppltn_cnt') * 100
	const infra = {
		hospital: sumProvided(raw, ['hsptl_cnt', 'clin_cnt']), park: n('park_cnt'), bus: n('busstop_cnt'),
		sports: n('sptsfclt_sum_cnt'), edu: sumProvided(raw, ['schl_cnt', 'chcarecntr_cnt', 'kndrgtn_cnt']),
		terminal: n('bustml_cnt'), rail: n('railstn_cnt'), parking: n('prkspc_cnt'), welfare: n('snwlfclt_cnt'),
		// Transport counts and parking spaces are not part of the reference's living-facility total.
		total: sumProvided(raw, ['hsptl_cnt', 'clin_cnt', 'snwlfclt_cnt', 'schl_cnt', 'chcarecntr_cnt', 'kndrgtn_cnt', 'park_cnt', 'sptsfclt_sum_cnt']),
	}
	return { raw, infra, popReg: n('respop_ppltn_cnt'), popLive: n('liveppltn_mmavg_cnt'), details: {
		buildingAge: n('arch_tyrs_avg_nvl'), apartment: n('aptcpx_lcpmt_hh_cnt'), farmland: n('agfrrgn_area_rt'),
		cardSpending: n('crcd_mmavg_use_amt') == null ? null : n('crcd_mmavg_use_amt') / 100000000,
		livingPopulation: n('liveppltn_mmavg_cnt'), infantShare: share('infant_ppltn_cnt'), youthShare: share('youth_ppltn_cnt'), elderlyShare: share('eldrly_ppltn_cnt'),
		businesses: n('bzent_cnt'), employees: n('prctr_cnt'),
	} }
}
export function settlementInfrastructureContext(dataset, scope, selected = null) {
	if (!dataset) return null
	const unit = selected?.unit === 'dong' ? 'DONG' : 'SGG'
	const record = selected ? dataset.infrastructure.find(row => row.anls_unit_se_cd === unit && String(row.rgn_cd) === selected.code)
		: scope !== 'ALL' ? dataset.infrastructure.find(row => row.anls_unit_se_cd === 'SGG' && row.rgn_nm === scope) : null
	const province = !selected && scope === 'ALL'
	const name = selected ? shortAreaName(selected.admNm) : province ? provinceLabel : scope
	const baseline = dataset.infrastructure.find(row => row.anls_unit_se_cd === region.infrastructureAverage[unit])
	let raw = record || {}
	if (province) {
		const siguns = dataset.infrastructure.filter(row => row.anls_unit_se_cd === 'SGG')
		const average = dataset.infrastructure.find(row => row.anls_unit_se_cd === region.infrastructureAverage.DONG)
		// Sum only additive observations, never ratios or precomputed averages.
		raw = Object.fromEntries(Object.keys(siguns[0] || {}).filter(key => key.endsWith('_cnt') || ['crcd_mmavg_use_amt', 'prkar'].includes(key))
			.map(key => { const values = siguns.map(row => settlementNumber(row[key])); return [key, values.some(v => v == null) ? null : values.reduce((a, b) => a + b, 0)] }))
		raw.arch_tyrs_avg_nvl = average?.arch_tyrs_avg_nvl
		raw.agfrrgn_area_rt = average?.agfrrgn_area_rt
	}
	return { ...infrastructureValues(raw), name, province, score: selected?.score ?? null, rank: selected?.rank ?? null,
		baseline: province ? null : infrastructureValues(baseline), baselineLabel: unit === 'DONG' ? `${region.shortName} 읍면동 평균` : `${region.shortName} ${region.districtLabel} 평균` }
}
export function settlementEvidence(row) {
	const facts = [
		['사업체', row.details?.businesses, '개'], ['생활인구', row.popLive, '명'],
		['병원·의원', row.infra?.hospital, '개'], ['교육시설', row.infra?.edu, '개'],
		['공원', row.infra?.park, '개'], ['버스정류장', row.infra?.bus, '개'],
	]
	return facts.filter(([, value]) => value != null).slice(0, 4).map(([label, value, unit]) => ({ label, value, unit }))
}
export function formatSettlementPeriod(period) {
	return /^\d{6}$/.test(String(period)) ? `${String(period).slice(0, 4)}.${String(period).slice(4)}` : '미제공'
}
export function prepareSettlementDatamart(payload, features) {
	if (!Array.isArray(payload?.dongs) || !payload.dongs.length || !Array.isArray(payload.infrastructure)) {
		throw new Error('정주환경 데이터마트 응답 형식이 올바르지 않습니다.')
	}
	const period = String(payload.meta?.period || payload.dongs[0].crtr_ym)
	const rows = payload.dongs.filter(row => String(row.crtr_ym) === period)
	if (!rows.length) throw new Error('선택한 생성월의 정주환경 분석 결과가 없습니다.')
	const needsDaesoMapping = rows.some(row => String(row.mois_dong_cd) === DAESO_BOUNDARY.current)
		&& !features.some(feature => String(feature.properties?.adm_cd2) === DAESO_BOUNDARY.current)
	const mappedFeatures = features.map(feature => needsDaesoMapping && String(feature.properties?.adm_cd2) === DAESO_BOUNDARY.previous
		? { ...feature, properties: { ...feature.properties, adm_cd2: DAESO_BOUNDARY.current, adm_nm: '충청북도 음성군 대소읍', source_boundary_code: DAESO_BOUNDARY.previous } }
		: feature)
	const byCode = new Map(mappedFeatures.map(feature => [String(feature.properties?.adm_cd2 || feature.properties?.adm_cd), feature]))
	const infrastructureRows = payload.infrastructure.filter(row => String(row.crtr_ym) === period)
	const infrastructure = new Map(infrastructureRows
		.filter(row => row.anls_unit_se_cd === 'DONG')
		.map(row => [String(row.rgn_cd), row]))
	const presetsByKey = new Map()
	const normalize = (row, unit = 'dong') => {
		const code = String(unit === 'dong' ? row.mois_dong_cd : row.sigun_cd)
		const feature = unit === 'dong' ? byCode.get(code) : null
		if (unit === 'dong' && !feature) throw new Error(`행정동 경계가 없는 데이터입니다: ${code}`)
		const weights = Object.fromEntries(keys.map(key => [key, settlementNumber(row[`${SETTLEMENT_FIELDS[key][0]}_wgvl_nvl`])]))
		if (keys.some(key => weights[key] == null || weights[key] < 0 || weights[key] > 10)) throw new Error('시나리오 가중치가 유효하지 않습니다.')
		presetsByKey.set(row.scnr_id, { key: row.scnr_id, label: row.scnr_nm, type: row.scnr_se_cd, weights })
		const infra = unit === 'dong' ? infrastructure.get(code) : infrastructureRows.find(item => item.anls_unit_se_cd === 'SGG' && String(item.rgn_cd) === code)
		const excluded = String(row.anls_excl_sect_cd_cn || '').split(',').filter(Boolean).map(key => excludedKeys[key] || key)
		const warnings = []
		if (infra?.hous_lcpmt_hstry_absn_yn === 'Y') warnings.push('공동주택 인허가 이력 없음')
		if (infra?.land_tot_imps_yn === 'Y') warnings.push('토지 집계 제외')
		if (infra?.fclt_tot_omsn_suspcn_yn === 'Y') warnings.push('시설 집계 누락 의심')
		if (infra?.sigun_ecnm_aprt_yn === 'Y') warnings.push('경제 지표에 시군 통계 배분값 포함')
		return {
			code, unit, feature, period, scenario: row.scnr_id, name: unit === 'dong' ? row.emd_nm : row.sigun_nm,
			admNm: feature?.properties.adm_nm || row.sigun_nm, sigun: row.sigun_nm, sigunCode: String(row.sigun_cd || ''), dongCount: settlementNumber(row.emd_cnt),
			scores: Object.fromEntries(keys.map(key => [key, settlementNumber(row[`${SETTLEMENT_FIELDS[key][0]}_idx`])])),
			sourceScore: settlementNumber(row.snths_idx), sourceRank: settlementNumber(row.ctpv_rnk), sigunRank: settlementNumber(row.sigun_rnk),
			excluded, warnings, ...infrastructureValues(infra),
		}
	}
	const normalized = rows.map(row => normalize(row))
	const siguns = (payload.siguns || []).filter(row => String(row.crtr_ym) === period).map(row => normalize(row, 'sigun'))
	const presets = [...presetsByKey.values()].sort((a, b) => scenarioOrder.indexOf(a.key) - scenarioOrder.indexOf(b.key))
	return { meta: { ...payload.meta, period, boundaryNote: needsDaesoMapping ? '대소읍은 제공된 최신 경계가 없어 종전 대소면 경계로 표시합니다.' : '' }, rows: normalized, siguns, infrastructure: infrastructureRows, presets, features: mappedFeatures }
}
export function findSettlementScenario(dataset, weights) {
	return dataset?.presets.find(preset => keys.every(key => preset.weights[key] === weights[key])) || null
}
export function settlementReferenceCalculation(row, weights) {
	let sum = 0, total = 0
	const excluded = []
	for (const key of keys) {
		const weight = settlementNumber(weights[key])
		if (weight == null || weight <= 0) continue
		if (row.scores[key] == null || row.excluded.includes(key)) { excluded.push(SETTLEMENT_FIELDS[key][1]); continue }
		sum += row.scores[key] * weight
		total += weight
	}
	return { sum, total, excluded, score: total ? Math.round(sum / total * 100) / 100 : null }
}
export function settlementReferenceScore(row, weights) { return settlementReferenceCalculation(row, weights).score }
export function buildSettlementRanking(dataset, weights, scope, lastPreset = 'industry', unit = 'dong') {
	if (!dataset) return []
	const preset = findSettlementScenario(dataset, weights)
	const scenario = preset?.key || lastPreset
	return (unit === 'sigun' ? dataset.siguns : dataset.rows).filter(row => row.scenario === scenario && (scope === 'ALL' || row.sigun === scope)).map(row => {
		const calculation = preset ? null : settlementReferenceCalculation(row, weights)
		const score = preset ? row.sourceScore : calculation.score
		const top = keys.filter(key => row.scores[key] != null && !row.excluded.includes(key))
			.sort((a, b) => row.scores[b] - row.scores[a]).slice(0, 2)
		const strengths = top.map(key => `${SETTLEMENT_FIELDS[key][1]} ${row.scores[key]}`).join(' · ')
		return { ...row, score, calculation, rank: preset ? (unit === 'sigun' || scope === 'ALL' ? row.sourceRank : row.sigunRank) : null, isReference: !preset, evidence: settlementEvidence(row),
			xaiReason: strengths ? `상위 부문지수: ${strengths}` : '—' }
	}).sort((a, b) => preset ? (a.rank ?? Infinity) - (b.rank ?? Infinity) : (b.score ?? -Infinity) - (a.score ?? -Infinity))
		.map((row, index) => ({ ...row, rank: row.isReference && row.score != null ? index + 1 : row.rank }))
}
const facilityCategories = { bus: 'bus', prk: 'parking', term: 'terminal', rail: 'rail', sch: 'edu', child: 'edu', knd: 'edu', senior: 'welfare', park: 'park', hosp: 'hospital', clin: 'hospital', spts: 'sports', fit: 'sports', swim: 'sports', dojo: 'sports' }
export function adaptSettlementFacilities(payload) {
	if (!Array.isArray(payload?.rows)) throw new Error('시설 위치 데이터 형식이 올바르지 않습니다.')
	const points = payload.rows.flatMap(row => {
		const lat = settlementNumber(row.lat), lng = settlementNumber(row.lot)
		const category = facilityCategories[row.fclt_type_cd]
		// Do not guess an administrative code for the eight unmapped source rows.
		if (!isRegionalDong(row.mois_dong_cd) || lat == null || lng == null || lat < -90 || lat > 90 || lng < -180 || lng > 180 || !category) return []
		return [{ id: `${row.crtr_ym}:${row.fclt_pstn_sn}`, admCode: String(row.mois_dong_cd), category, name: row.fclt_nm || '시설명 미제공', kind: row.fclt_type_nm,
			lat, lng, address: [row.sgg_nm, row.emd_nm].filter(Boolean).join(' ') }]
	})
	return { meta: payload.meta, points, omittedCount: payload.rows.length - points.length }
}
