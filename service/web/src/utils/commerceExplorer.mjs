import { region as areaProfile } from './region.mjs'
import { distributionSeries, pairedSeries, industrySeries, numberOrNull, sumField, ratioFields, formatNumber } from './commerceDatamart.mjs'

export const EXPLORER_TABS = [
	{ key: 'card', label: '카드 매출' }, { key: 'living', label: '생활인구·이동' },
	{ key: 'stores', label: '점포 현황' }, { key: 'residents', label: '인구·생활시설' },
]
const COLORS = ['#3b82f6', '#22d3a5', '#a78bfa', '#38c4f0', '#ec4899']
const total = values => values.length && values.every(Number.isFinite) ? values.reduce((sum, value) => sum + value, 0) : null
const divide = (a, b, multiplier = 1) => a !== null && b !== null && b > 0 ? a / b * multiplier : null
const rounded = value => value === null ? null : Number(value.toFixed(2))
const display = (value, places = 2) => formatNumber(value, places)
const percentItems = items => {
	const denominator = total(items.map(item => item.value))
	return items.map(item => ({ ...item, value: divide(item.value, denominator, 100) }))
}
const top = (items, count) => [...items].sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity)).slice(0, count)
function bars(items, label, { horizontal = false, color = COLORS[0] } = {}) {
	return { type: 'bar', data: { labels: items.map(item => item.name), datasets: [{ label, data: items.map(item => rounded(item.value)), backgroundColor: color, borderRadius: 3 }] }, options: { indexAxis: horizontal ? 'y' : 'x', plugins: { legend: { display: false } } } }
}
function pairs(first, second, labels, { stacked = false, type = 'bar' } = {}) {
	const data = pairedSeries(first, second, labels)
	data.labels = data.labels.map(label => /^\d{6}$/.test(label) ? `${label.slice(0, 4)}.${label.slice(4)}` : label)
	data.datasets = data.datasets.map((dataset, index) => ({ ...dataset, data: dataset.data.map(rounded), backgroundColor: COLORS[index], borderColor: COLORS[index], borderRadius: 3, pointRadius: 2, tension: .3 }))
	return { type, data, options: { scales: { x: { stacked }, y: { stacked } } } }
}
const one = (id, title, unit, chart, info) => ({ id, title, unit, info, tabs: [], charts: { main: chart } })
const kpi = (label, value, unit, info) => ({ label, value, unit, info })

export function cardYearChange(items, period) {
	if (!/^\d{6}$/.test(String(period))) return null
	const map = new Map(items.map(item => [item.code, item.value]))
	const date = new Date(Date.UTC(Number(period.slice(0, 4)), Number(period.slice(4)) - 1, 1))
	const months = Array.from({ length: 24 }, (_, offset) => {
		const month = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() - offset, 1))
		return `${month.getUTCFullYear()}${String(month.getUTCMonth() + 1).padStart(2, '0')}`
	})
	const current = total(months.slice(0, 12).map(month => map.get(month)))
	const previous = total(months.slice(12).map(month => map.get(month)))
	return current !== null && previous !== null && previous > 0 ? (current / previous - 1) * 100 : null
}

export function facilityComparison(rows, provincialRows, regionCount, provinceCount, cityRows = [], cityCount = 0) {
	const local = new Map(distributionSeries(rows, 'fac_cnt').map(item => [item.code, item]))
	const city = new Map(distributionSeries(cityRows, 'fac_cnt').map(item => [item.code, item]))
	const base = distributionSeries(provincialRows, 'fac_cnt')
	return base.map(item => {
		const localValue = local.get(item.code)?.value ?? (local.has(item.code) ? null : local.size ? 0 : null)
		const cityValue = city.get(item.code)?.value ?? (city.has(item.code) ? null : city.size ? 0 : null)
		const mean = divide(item.value, provinceCount)
		return { ...item, count: localValue, value: divide(divide(localValue, regionCount), mean), cityValue: divide(divide(cityValue, cityCount), mean) }
	})
}

export function buildCommerceExplorer({ rows = [], regions = [], industries = [], period = '', provincialRows = rows, provinceCount = regions.length, cityRows = [], cityCount = 0, originNames = {} } = {}) {
	const series = (type, divisor) => distributionSeries(rows, type, divisor).map(item => /^store_(open|close)_year$/.test(type) ? { ...item, order: Number(item.code) } : item)
	const cards = series('card_month', 1e8)
	const outer = series('card_month_outer', 1e8)
	const outside = new Map(outer.map(item => [item.code, item.value]))
	const inner = cards.map(item => ({ ...item, value: item.value !== null && outside.has(item.code) && outside.get(item.code) !== null && outside.get(item.code) <= item.value ? item.value - outside.get(item.code) : null }))
	const cardAverage = total(regions.map(row => divide(numberOrNull(row.crcd_use_amt), numberOrNull(row.crcd_tot_mcnt), 1e-8)))
	const cardYoy = cardYearChange(cards, period)
	const cardOrigins = percentItems(series('card_origin'))
	const customer = {
		weekday: bars(percentItems(series('card_wkday')), '매출 비중(%)', { color: ['#3b82f6', '#3b82f6', '#3b82f6', '#3b82f6', '#3b82f6', '#22d3a5', '#22d3a5'] }),
		gender: bars(percentItems(series('card_gender')).map(item => ({ ...item, name: ({ M: '남성', F: '여성', ETC: '기타' })[item.code] || item.name })), '매출 비중(%)', { color: COLORS[2] }),
		age: bars(percentItems(series('card_age')).map(item => ({ ...item, name: item.code === 'ETC' ? '기타' : item.name })), '매출 비중(%)', { color: COLORS[2] }),
	}
	const living = sumField(regions, 'avg_dlylvng_ppltn_cnt')
	const weekdays = sumField(regions, 'wkdy_avg_dlylvng_ppltn_cnt')
	const weekends = sumField(regions, 'wknd_avg_dlylvng_ppltn_cnt')
	const weekendRatio = divide(weekends, weekdays)
	const residents = sumField(regions, 'ppltn_cnt')
	const hoursWd = series('lp_hour_wd'), hoursWe = series('lp_hour_we')
	const weekendHours = new Map(hoursWe.map(item => [item.code, item.value]))
	const hours = hoursWd.map(item => ({ ...item, name: `${item.code}시`, value: item.value !== null && weekendHours.get(item.code) != null ? (item.value * 5 + weekendHours.get(item.code) * 2) / 7 : null }))
	const peak = top(hours.filter(item => item.value !== null), 1)[0]
	const maxHour = hours.length ? Math.max(...hours.map(item => item.value ?? -Infinity)) : null
	const hourly = bars(hours.map(item => ({ ...item, value: divide(item.value, maxHour, 100) })), '생활인구')
	hourly.type = 'line'; hourly.data.datasets[0] = { ...hourly.data.datasets[0], borderColor: '#38c4f0', backgroundColor: 'rgba(56,196,240,.15)', fill: true, tension: .35, pointRadius: 2 }
	const origin = series('mv_origin').map(item => ({ ...item, name: originNames[item.code] || item.name }))
	const closed = sumField(regions, 'clsbiz_stor_cnt'), baseStores = sumField(regions, 'bscs_sals_stor_cnt')
	const closedRatio = divide(closed, baseStores)
	const households = sumField(regions, 'hh_cnt'), singleShare = ratioFields(regions, 'onepsn_hh_cnt', 'hh_cnt')
	const pyramid = pairs(series('pop_age_m').map(item => ({ ...item, value: item.value === null ? null : -item.value })), series('pop_age_f'), ['남성', '여성'], { stacked: true })
	pyramid.data.datasets[1].backgroundColor = '#ec4899'
	pyramid.options = { indexAxis: 'y', scales: { x: { stacked: true, ticks: { callback: value => display(Math.abs(value), 0) } }, y: { stacked: true, reverse: true } }, plugins: { tooltip: { callbacks: { label: context => `${context.dataset.label} ${display(Math.abs(context.raw), 0)}명` } } } }
	const facilities = facilityComparison(rows, provincialRows, regions.length, provinceCount, cityRows, cityCount)
	const ratios = bars(facilities, `${areaProfile.shortName} 평균 대비 시설 수준`, { horizontal: true, color: '#38c4f0' })
	ratios.reference = 1; ratios.comparison = cityCount ? facilities.map(item => item.cityValue) : []
	ratios.options.scales = { x: { min: 0, suggestedMax: Math.max(2, ...facilities.flatMap(item => [item.value || 0, item.cityValue || 0])) * 1.1 } }
	return {
		card: {
			kpis: [kpi('월평균 카드매출액', display(cardAverage), '억원', '분석기간 카드매출액을 해당 기간의 개월 수로 나눈 값입니다.'), kpi('전년 대비 매출 증감', display(cardYoy), '%', '최근 12개월 매출을 직전 12개월 매출과 비교합니다.'), kpi('외지인 매출 비중', display(ratioFields(regions, 'otsd_sigun_crcd_use_amt', 'crcd_use_amt')), '%', '외지인의 카드매출액 ÷ 전체 카드매출액 × 100'), kpi('주말(토·일) 매출 비중', display(ratioFields(regions, 'wknd_crcd_use_amt', 'crcd_use_amt')), '%', '토·일요일 카드매출액 ÷ 전체 카드매출액 × 100')],
			panels: [one('monthly', '월별 카드매출액', '단위: 억원', pairs(inner, outer, ['내지인', '외지인'], { stacked: true }), '월별 매출을 내지인과 외지인으로 나누어 표시합니다.'), { id: 'customers', title: '요일·고객별 매출', unit: '단위: %', info: '각 구분의 매출액을 전체 매출액으로 나눈 비중입니다.', tabs: [{ key: 'weekday', label: '요일' }, { key: 'gender', label: '성별' }, { key: 'age', label: '연령' }], charts: customer }, { id: 'origins', title: '외지인 매출 유입지 TOP 5', unit: '단위: %', info: '외지인 매출의 출발 지역별 비중과 업종별 매출 합계입니다.', tabs: [{ key: 'origin', label: '유입지' }, { key: 'industry', label: '업종별 매출', title: '업종별 카드매출 TOP 8', unit: '단위: 억원' }], charts: { origin: bars(top(cardOrigins, 5), '외지인 매출 비중(%)', { horizontal: true, color: COLORS[1] }), industry: bars(top(industrySeries(industries, 'sclsf', 'crcd_use_amt'), 8).map(item => ({ ...item, value: item.value === null ? null : item.value / 1e8 })), '카드매출액', { horizontal: true }) } }],
		},
		living: {
			kpis: [kpi('평균 생활인구', display(living, 2), '명', '시간대별 생활인구를 평균한 값입니다.'), kpi('생활인구 최대 시간대', peak ? peak.code : '—', '시', '평일·주말 시간대별 생활인구를 5:2로 가중평균한 값이 가장 높은 시간대입니다.'), kpi('평일 대비 주말 생활인구', weekendRatio === null ? '—' : `${display(Math.abs((weekendRatio - 1) * 100))}% ${weekendRatio >= 1 ? '많음' : '적음'}`, '', '(주말 평균 생활인구 ÷ 평일 평균 생활인구 − 1) × 100'), kpi('주민등록 대비 생활인구', display(divide(living, residents), 2), '배', '평균 생활인구 ÷ 주민등록 인구')],
			panels: [one('monthly', '월별 생활인구', '단위: 명', { ...pairs(series('lp_month_wd'), series('lp_month_we'), ['평일', '주말']), displayDigits: 2 }, '월별 평일·주말의 시간대 평균 생활인구입니다.'), one('hourly', '시간대별 생활인구', '단위: 최대 시간 = 100', hourly, '평일·주말을 5:2로 가중평균한 뒤 최대 시간대 값을 100으로 환산합니다.'), { id: 'movement', title: '유입 이동 현황', unit: '단위: %', info: '이동 목적별 비중과 전체 유입 이동 중 출발 지역별 비중입니다.', tabs: [{ key: 'purpose', label: '이동 목적' }, { key: 'origin', label: '출발 지역' }], charts: { purpose: bars(percentItems(series('mv_purpose')), '이동 비중(%)', { horizontal: true, color: COLORS[2] }), origin: bars(top(percentItems(origin), 5), '유입 비중(%)', { horizontal: true, color: COLORS[1] }) } }],
		},
		stores: {
			kpis: [kpi('영업 점포', display(sumField(regions, 'crtr_sals_stor_cnt'), 0), '개', '기준일에 영업 중인 점포 수입니다.'), kpi('최근 1년 개업', display(sumField(regions, 'opbiz_stor_cnt'), 0), '개', '기준일 이전 1년 동안 개업한 점포 수입니다.'), kpi('최근 1년 폐업', display(closed, 0), '개', '기준일 이전 1년 동안 폐업한 점포 수입니다.'), kpi('점포 생존율', display(closedRatio === null ? null : (1 - closedRatio) * 100), '%', '(1 − 최근 1년 폐업 점포 ÷ 기초 영업 점포) × 100')],
			panels: [one('openclose', '연도별 개업·폐업', '단위: 개', pairs(series('store_open_year'), series('store_close_year'), ['개업', '폐업']), '연도별 개업 및 폐업 점포 수입니다.'), one('duration', '영업기간 분포', '단위: 개', bars(series('store_oper_bin'), '영업 점포', { color: '#38bdf8' }), '영업 중인 점포를 영업기간별로 구분합니다.'), one('composition', '업종 구성 (영업 점포)', '단위: 개', bars(top(series('store_induty'), 8), '영업 점포', { horizontal: true }), '영업 점포가 많은 상위 8개 업종입니다.')],
		},
		residents: {
			kpis: [kpi('주민등록 인구', display(residents, 0), '명', '선택 지역의 주민등록 인구입니다.'), kpi('세대 수 · 1인가구', `${display(households, 0)} · ${display(singleShare)}%`, '', '전체 세대 수와 전체 세대 중 1인가구 비중입니다.'), kpi('60세 이상 비율', display(ratioFields(regions, 'age60ge_ppltn_cnt', 'ppltn_cnt')), '%', '60세 이상 인구 ÷ 주민등록 인구 × 100'), kpi('등록 외국인', display(sumField(regions, 'reg_frgnr_cnt'), 0), '명', '선택 지역의 등록 외국인 수입니다.')],
			panels: [one('pyramid', '인구 피라미드 (주민등록)', '단위: 명', pyramid, '주민등록 인구를 성별과 연령대별로 구분합니다.'), one('facilities', `${areaProfile.shortName} 평균 대비 시설 수준`, '단위: 배', ratios, `선택 지역의 행정동당 시설 수를 ${areaProfile.shortName} 행정동당 평균과 비교합니다.`), one('percapita', '주민 1만 명당 시설', '단위: 개/만 명', bars(facilities.filter(item => item.code !== 'bus').map(item => ({ ...item, value: divide(item.count, residents, 10000) })), '주민 1만 명당 시설', { horizontal: true, color: COLORS }), '시설 수 ÷ 주민등록 인구 × 10,000')],
		},
	}
}
