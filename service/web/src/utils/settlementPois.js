// Map-only categories: facility totals and recommendation scores have separate data models.
export const SETTLEMENT_POI_CATEGORIES = [
	{ key: 'hospital', label: '병원·의원', icon: 'mdi-hospital-box-outline', color: '#ff9ba5' },
	{ key: 'park', label: '공원', icon: 'mdi-pine-tree', color: '#4fd7a6' },
	{ key: 'bus', label: '버스정류장', icon: 'mdi-bus-stop', color: '#6ca8ff' },
	{ key: 'sports', label: '체육시설', icon: 'mdi-dumbbell', color: '#ffc76e' },
	{ key: 'edu', label: '교육 인프라', icon: 'mdi-school-outline', color: '#b0a3ff' },
	{ key: 'terminal', label: '버스터미널', icon: 'mdi-bus', color: '#67dce8' },
	{ key: 'rail', label: '철도역', icon: 'mdi-train', color: '#99c8ff' },
	{ key: 'parking', label: '주차장', icon: 'mdi-parking', color: '#f2df86' },
	{ key: 'welfare', label: '노인복지시설', icon: 'mdi-hand-heart', color: '#ffb8db' },
]

export function indexSettlementPois(points) {
	const byCode = new Map()
	for (const point of points) {
		if (!byCode.has(point.admCode)) byCode.set(point.admCode, [])
		byCode.get(point.admCode).push(point)
	}
	return byCode
}

export function selectSettlementPois(byCode, features, selectedCode, categories) {
	const codes = new Set(features.map(feature => feature.properties?.adm_cd2 || feature.properties?.adm_cd))
	if (selectedCode && !codes.has(selectedCode)) return []
	const enabled = new Set(categories)
	return [...(selectedCode ? [selectedCode] : codes)]
		.flatMap(code => byCode.get(code) || [])
		.filter(point => enabled.has(point.category))
}
