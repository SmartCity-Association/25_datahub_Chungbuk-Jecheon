import { numberOrNull, sumField, distributionSeries } from './commerceDatamart.mjs'

export function commerceIndustryOptions(bundle) {
	const options = new Map()
	for (const row of bundle.industries) {
		const code = String(row.ksic_sclsf_cd || '')
		if (!code || options.has(code)) continue
		options.set(code, {
			code, name: row.ksic_sclsf_nm || code,
			majorCode: String(row.ksic_lclsf_cd || ''), majorName: row.ksic_lclsf_nm || '',
		})
	}
	return [...options.values()].sort((a, b) => a.code.localeCompare(b.code))
}

export function commerceIndustryRows(bundle, industryCode, scope = 'ALL') {
	if (industryCode === 'ALL') return commerceAllIndustryRows(bundle, scope)
	const regions = new Map(bundle.regions.filter(row => scope === 'ALL' || row.sgg_cd === scope).map(row => [row.code, row]))
	return bundle.industries.filter(row => String(row.ksic_sclsf_cd) === industryCode && String(row.crtr_ym) === bundle.meta.period && regions.has(String(row.mois_dong_cd)))
		.map(row => {
			const region = regions.get(String(row.mois_dong_cd))
			return {
				code: region.code, name: region.name, sigun: region.sgg, sigunCode: region.sgg_cd,
				label: `${region.sgg} ${region.name}`, industry: row.ksic_sclsf_nm, industryCode,
				demand: numberOrNull(row.potntl_dmd_idx), opportunity: row.dmdoppty_yn === 'Y',
				stores: numberOrNull(row.sply_stor_cnt), sales: numberOrNull(row.crcd_use_amt),
				transactions: numberOrNull(row.crcd_use_nocs),
			}
		})
}

export function rankCommerceIndustry(rows, opportunitiesOnly = false) {
	return rows.filter(row => row.demand !== null && (!opportunitiesOnly || row.opportunity))
		.sort((a, b) => b.demand - a.demand || (a.stores ?? Infinity) - (b.stores ?? Infinity) || a.code.localeCompare(b.code))
}

export function summarizeCommerceIndustry(rows) {
	const scores = rows.map(row => row.demand).filter(value => value !== null)
	return {
		regionCount: rows.length, opportunityCount: rows.filter(row => row.opportunity).length,
		demand: scores.length ? scores.reduce((sum, value) => sum + value, 0) / scores.length : null,
		stores: sumField(rows, 'stores'), sales: sumField(rows, 'sales'), transactions: sumField(rows, 'transactions'),
	}
}

export function industryDemandColor(value) {
	if (value === null) return '#253b4e'
	return value >= 80 ? '#163f78' : value >= 60 ? '#22569b' : value >= 40 ? '#336fb8' : value >= 20 ? '#4f8bcf' : '#a9cdf0'
}

// Province totals come from the region mart, which includes stores outside the
// subset covered by industry-specific opening/closing statistics.
export function commerceAllIndustryRows(bundle, scope = 'ALL') {
	const groups = new Map()
	for (const row of bundle.industries) {
		if (String(row.crtr_ym) !== bundle.meta.period) continue
		const code = String(row.mois_dong_cd)
		const group = groups.get(code) || new Map()
		group.set(String(row.ksic_sclsf_cd), row)
		groups.set(code, group)
	}
	return bundle.regions.filter(region => scope === 'ALL' || region.sgg_cd === scope).map(region => {
		const industries = [...(groups.get(region.code)?.values() || [])]
		const opportunities = industries.filter(row => row.dmdoppty_yn === 'Y')
		return {
			code: region.code, name: region.name, sigun: region.sgg, sigunCode: region.sgg_cd,
			label: `${region.sgg} ${region.name}`, industry: '전체 업종', industryCode: 'ALL',
			demand: null, opportunity: opportunities.length > 0, opportunityCount: opportunities.length,
			opportunityIndustries: opportunities.map(row => ({ code: String(row.ksic_sclsf_cd), name: row.ksic_sclsf_nm, demand: numberOrNull(row.potntl_dmd_idx) }))
				.sort((a, b) => (b.demand ?? -Infinity) - (a.demand ?? -Infinity) || a.code.localeCompare(b.code)),
			stores: numberOrNull(region.crtr_sals_stor_cnt), sales: numberOrNull(region.crcd_use_amt),
			transactions: numberOrNull(region.crcd_use_nocs),
		}
	})
}

export function rankAllCommerceIndustries(rows, opportunitiesOnly = false) {
	return rows.filter(row => !opportunitiesOnly || row.opportunity)
		.sort((a, b) => b.opportunityCount - a.opportunityCount || a.code.localeCompare(b.code))
}

export function commerceOpportunityColor(count) {
	return count >= 2 ? '#22569b' : count === 1 ? '#4f8bcf' : '#253b4e'
}

export function buildIndustryStoreCharts(rows, allIndustries = false) {
	const series = (type) => distributionSeries(rows.map(row => allIndustries ? row : ({
		...row, dstb_type_cd: row.stats_type_cd, dstb_artcl_cd: row.stats_artcl_cd, dstb_nvl: row.stor_cnt,
	})), type)
	const prefix = allIndustries ? 'store' : 'ind'
	const opened = series(`${prefix}_open_year`), closed = series(`${prefix}_close_year`)
	const years = [...new Set([...opened, ...closed].map(row => row.code))].sort((a, b) => a.localeCompare(b))
	const chart = (labels, datasets) => ({ type: 'bar', data: { labels, datasets }, options: { scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } } })
	const dataset = (label, data, color) => ({ label, data, backgroundColor: color, borderRadius: 3 })
	const byYear = items => { const map = new Map(items.map(row => [row.code, row.value])); return years.map(year => map.get(year) ?? null) }
	const duration = series(`${prefix}_oper_bin`).sort((a, b) => a.code.localeCompare(b.code, undefined, { numeric: true }))
	return {
		openClose: chart(years, [dataset('개업', byYear(opened), '#3b82f6'), dataset('폐업', byYear(closed), '#22d3a5')]),
		duration: chart(duration.map(row => row.name), [dataset('영업 점포', duration.map(row => row.value), '#38bdf8')]),
	}
}
