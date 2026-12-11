import { numberOrNull, round } from './commerceDatamart.mjs'

export const COMMERCE_SECTORS = [
	{ key: 'population', field: 'ppltn_sect_scr', label: '인구활력', color: '#8b5cf6' },
	{ key: 'economy', field: 'ecnm_sect_scr', label: '지역경제활력', color: '#f59e0b' },
	{ key: 'infrastructure', field: 'infra_sect_scr', label: '생활인프라향유', color: '#10b981' },
	{ key: 'land', field: 'land_sect_scr', label: '국토인프라효율', color: '#3b82f6' },
]

export const COMMERCE_FACILITY_TYPES = [
	{ key: 'market', label: '전통시장', icon: 'mdi-store', color: '#f59e0b' },
	{ key: 'mall', label: '대규모점포', icon: 'mdi-shopping', color: '#e879f9' },
	{ key: 'culture', label: '공연문화', icon: 'mdi-theater', color: '#a78bfa' },
	{ key: 'univ', label: '대학', icon: 'mdi-school', color: '#818cf8' },
	{ key: 'hospital', label: '병원', icon: 'mdi-hospital-building', color: '#f87171' },
	{ key: 'clinic', label: '의원', icon: 'mdi-medical-bag', color: '#fb7185' },
	{ key: 'pharmacy', label: '약국', icon: 'mdi-pill', color: '#34d399' },
	{ key: 'bus', label: '버스정류장', icon: 'mdi-bus', color: '#38bdf8' },
	{ key: 'rail', label: '철도역', icon: 'mdi-train', color: '#60a5fa' },
	{ key: 'terminal', label: '터미널', icon: 'mdi-bus-stop', color: '#2dd4bf' },
	{ key: 'parking', label: '주차장', icon: 'mdi-parking', color: '#fbbf24' },
	{ key: 'sports', label: '체육시설', icon: 'mdi-dumbbell', color: '#4ade80' },
]

export const defaultCommerceWeights = () => Object.fromEntries(COMMERCE_SECTORS.map(sector => [sector.key, 25]))
const weightValue = value => Math.max(0, Math.min(100, numberOrNull(value) ?? 0))
export function equalCommerceWeights(weights) {
	const values = COMMERCE_SECTORS.map(sector => weightValue(weights[sector.key]))
	return values[0] > 0 && values.every(value => value === values[0])
}
export function commerceWeightShares(weights) {
	const total = COMMERCE_SECTORS.reduce((sum, sector) => sum + weightValue(weights[sector.key]), 0)
	return Object.fromEntries(COMMERCE_SECTORS.map(sector => [sector.key, total ? round(weightValue(weights[sector.key]) / total * 100, 1) : 0]))
}
export function applyCommerceWeights(regions, weights) {
	// The default view retains the source index; only explicit custom weights recalculate it.
	if (equalCommerceWeights(weights)) return regions
	return regions.map(row => {
		let total = 0, weighted = 0, missing = false
		for (const sector of COMMERCE_SECTORS) {
			const weight = weightValue(weights[sector.key])
			if (!weight) continue
			const value = numberOrNull(row[sector.field])
			if (value === null) missing = true
			else weighted += value * weight
			total += weight
		}
		return { ...row, 종합: total && !missing ? round(weighted / total) : null }
	})
}
export function compareCommerceScores(a, b, field = 'score') {
	const left = numberOrNull(a[field]), right = numberOrNull(b[field])
	return (right ?? -Infinity) - (left ?? -Infinity) || String(a.code || '').localeCompare(String(b.code || ''))
}
export function selectCommerceFacilities(facilities, regions) {
	const allowed = new Set(regions.map(row => row.code))
	return facilities.filter(facility => allowed.has(facility.dongCode))
}
export function commerceFacilityMarkers(facilities, regions, enabled) {
	const types = new Set(enabled)
	const categoryByKey = Object.fromEntries(COMMERCE_FACILITY_TYPES.map(type => [type.key, type]))
	return selectCommerceFacilities(facilities, regions).filter(facility => types.has(facility.type)).map(facility => {
		const category = categoryByKey[facility.type]
		return { id: facility.key, dongCode: facility.dongCode, lat: facility.center.lat, lng: facility.center.lng, category: category.key,
			categoryLabel: category.label, name: facility.name, kind: facility.typeName, address: facility.region,
			color: category.color, icon: category.icon, title: `${facility.name} · ${facility.region}`,
			html: `<span class="commerce-facility-marker" style="color:${category.color}"><span class="mdi ${category.icon}" aria-hidden="true"></span></span>` }
	})
}
