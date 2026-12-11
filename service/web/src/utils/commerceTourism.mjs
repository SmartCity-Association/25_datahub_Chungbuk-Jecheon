import { numberOrNull } from './commerceDatamart.mjs'

const requiredLists = ['monthly', 'hourly', 'demographics', 'industries', 'summary']
const lists = [...requiredLists, 'cctvDaily']
const numericFields = {
	monthly: ['dlylvng_ppltn_cnt', 'rsdnt_crcd_use_amt', 'vstr_crcd_use_amt'],
	hourly: ['avg_dlylvng_ppltn_cnt'],
	demographics: ['crcd_use_amt', 'crcd_use_nocs'],
	industries: ['crcd_use_amt', 'crcd_use_amt_rt'],
	summary: ['dlylvng_ppltn_wknd_rt', 'vstr_crcd_use_amt_wknd_rt', 'crcd_use_sls_amt', 'tsmm_crcf', 'prvmm_crcf'],
	cctvDaily: ['vhcl_cntom'],
}
const periodPattern = /^\d{4}(0[1-9]|1[0-2])$/
const dayNames = ['평일', '주말']
const colors = ['#60a5fa', '#f59e0b']
const eok = value => value === null ? null : value / 1e8

export function normalizeTourismPayload(payload) {
	if (!payload || requiredLists.some(key => !Array.isArray(payload[key])) || (payload.cctvDaily !== undefined && !Array.isArray(payload.cctvDaily))) throw new Error('관광지·상권 집계 응답 형식이 올바르지 않습니다.')
	return { meta: payload.meta || {}, ...Object.fromEntries(lists.map(key => [key, (payload[key] || []).map(row => ({
		...row, ...Object.fromEntries(numericFields[key].map(field => [field, numberOrNull(row[field])])),
	}))])) }
}

function sum(rows, field) {
	if (!rows.length) return null
	const values = rows.map(row => numberOrNull(row[field]))
	return values.some(value => value === null) ? null : values.reduce((total, value) => total + value, 0)
}
function ratio(numerator, denominator) {
	return numerator === null || denominator === null || denominator <= 0 ? null : numerator / denominator * 100
}
function periodsOf(rows) { return [...new Set(rows.map(row => String(row.crtr_ym)).filter(value => periodPattern.test(value)))].sort() }
export function tourismPeriodLabel(periods) {
	if (!periods.length) return '관측기간 미제공'
	const format = value => `${value.slice(0, 4)}.${value.slice(4)}`
	return periods.length === 1 ? format(periods[0]) : `${format(periods[0])}–${format(periods.at(-1))}`
}
export function tourismDateLabel(dates) {
	if (!dates.length) return '관측기간 미제공'
	const format = value => `${value.slice(0, 4)}.${value.slice(4, 6)}.${value.slice(6, 8)}`
	return dates.length === 1 ? format(dates[0]) : `${format(dates[0])}–${format(dates.at(-1))}`
}
const dataset = (label, data, index) => ({ label, data, borderColor: colors[index], backgroundColor: colors[index], borderWidth: 2, pointRadius: 2, tension: .15 })
function paired(labels, rows, key, field, groupKey, groups, transform = value => value) {
	return { labels, datasets: groups.map(([group, label], index) => dataset(label, labels.map(value => transform(sum(rows.filter(row => String(row[key]) === value && row[groupKey] === group), field))), index)) }
}

function matchesTarget(row, target) {
  return !!target && row.poi_nm === (target.sourceName || target.name)
    && row.poi_clsf_nm === (target.type === 'tourism' ? '관광지' : '상권')
}

export function tourismTargetData(data, target) {
	const selected = Object.fromEntries(lists.map(key => [key, (data?.[key] || []).filter(row => matchesTarget(row, target))]))
	const { monthly, hourly, demographics, industries } = selected
	const cctvDates = [...new Set(selected.cctvDaily.map(row => String(row.crtr_ymd)))].sort()
	const cctvTotal = sum(selected.cctvDaily, 'vhcl_cntom')
	// Average daily camera totals, not camera-row averages. Missing dates are not zero observations.
	const cctvAverage = cctvTotal === null || !cctvDates.length ? null : cctvTotal / cctvDates.length
	const cctv = Object.fromEntries(['전체', ...dayNames].map(day => [day, {
		labels: cctvDates,
		datasets: (day === '전체' ? dayNames : [day]).map(group => ({
			...dataset(`${group} 통과 차량`, cctvDates.map(date => sum(selected.cctvDaily.filter(row => String(row.crtr_ymd) === date && row.wkdy_wknd_se_nm === group), 'vhcl_cntom')), dayNames.indexOf(group)),
			grouped: false,
		})),
	}]))
	const summary = selected.summary[0] || null
	const periods = periodsOf(monthly)
	const residentSales = sum(monthly, 'rsdnt_crcd_use_amt'), visitorSales = sum(monthly, 'vstr_crcd_use_amt')
	const sales = residentSales === null || visitorSales === null ? null : residentSales + visitorSales
	const monthlyCard = {
		labels: periods,
		datasets: [['rsdnt_crcd_use_amt', '거주자'], ['vstr_crcd_use_amt', '방문자']].map(([field, label], index) => dataset(label, periods.map(period => eok(sum(monthly.filter(row => String(row.crtr_ym) === period), field))), index)),
	}
	const hours = [...new Set(hourly.map(row => String(row.tmzon_cd)))].sort()
	const industryNames = [...new Set(industries.map(row => row.ksic_sclsf_nm))]
		.sort((a, b) => (sum(industries.filter(row => row.ksic_sclsf_nm === b), 'crcd_use_amt') ?? -Infinity) - (sum(industries.filter(row => row.ksic_sclsf_nm === a), 'crcd_use_amt') ?? -Infinity))
	const demographic = dimension => {
		// Gender and age describe the same sales independently; never sum dimensions.
		const rows = demographics.filter(row => row.dmnsn_se_cd === dimension)
		const values = [...new Set(rows.map(row => row.dmnsn_vl))].sort((a, b) => dimension === 'age' ? parseInt(a, 10) - parseInt(b, 10) : a.localeCompare(b))
		const result = paired(values, rows, 'dmnsn_vl', 'crcd_use_amt', 'wkdy_wknd_se_nm', dayNames.map(day => [day, day]), eok)
		result.labels = values.map(value => ({ F: '여성', M: '남성' }[value] || value))
		return result
	}
	return {
		...selected, summary, periods, demographicPeriods: periodsOf(demographics), periodLabel: tourismPeriodLabel(periods),
		cctvDates, cctvPeriodLabel: tourismDateLabel(cctvDates), cctvCameras: [...new Set(selected.cctvDaily.map(row => row.cctv_nm))],
		metrics: {
			cctvAverage,
			populationTotal: sum(monthly, 'dlylvng_ppltn_cnt'),
			visitorSalesShare: ratio(visitorSales, sales),
			weekendVisitorSalesShare: summary?.vstr_crcd_use_amt_wknd_rt ?? null,
			weekendPopulationShare: summary?.dlylvng_ppltn_wknd_rt ?? null,
			// This source field is already in 억원. No second currency conversion.
			totalSalesEok: summary?.crcd_use_sls_amt ?? null,
		},
		charts: {
			cctv,
			population: {
				월별: paired(periods, monthly, 'crtr_ym', 'dlylvng_ppltn_cnt', 'wkdy_wknd_se_nm', dayNames.map(day => [day, day])),
				// Each source key is one time-of-day average, not a monthly total.
				시간대: paired(hours, hourly, 'tmzon_cd', 'avg_dlylvng_ppltn_cnt', 'wkdy_wknd_se_nm', dayNames.map(day => [day, day])),
			},
			card: { 월별: monthlyCard, 업종별: paired(industryNames.slice(0, 10), industries, 'ksic_sclsf_nm', 'crcd_use_amt', 'rsdnt_vstr_se_cd', [['RES', '거주자'], ['VIS', '방문자']], eok), 성별: demographic('gndr'), 연령대: demographic('age') },
		},
	}
}

export function tourismComparison(data, targets) {
	return targets.flatMap(target => {
		const row = data?.summary?.find(row => matchesTarget(row, target))
		if (!row || row.vstr_crcd_use_amt_wknd_rt === null || row.dlylvng_ppltn_wknd_rt === null) return []
		return [{ ...target, x: row.vstr_crcd_use_amt_wknd_rt, y: row.dlylvng_ppltn_wknd_rt, vitalityType: row.vtlty_type_nm, totalSalesEok: row.crcd_use_sls_amt }]
	})
}
