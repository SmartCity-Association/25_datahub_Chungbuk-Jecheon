import { region, provinceLabel, districtName, shortAreaName } from './region.mjs'
export const INDICATORS = [
	{ key: 'pop',     label: '인구',        color: '#8B5CF6', icon: 'mdi-account-group-outline' },
	{ key: 'econ',    label: '경제',        color: '#F59E0B', icon: 'mdi-chart-line' },
	{ key: 'house',   label: '주거',        color: '#10B981', icon: 'mdi-home-city-outline' },
	{ key: 'land',    label: '토지',        color: '#A16207', icon: 'mdi-terrain' },
	{ key: 'traffic', label: '교통 인프라', color: '#3B82F6', icon: 'mdi-bus' },
	{ key: 'edu',     label: '교육 인프라', color: '#7C3AED', icon: 'mdi-school-outline' },
	{ key: 'health',  label: '보건·의료',   color: '#EF4444', icon: 'mdi-hospital-box-outline' },
	{ key: 'nature',  label: '자연·건강',   color: '#22C55E', icon: 'mdi-leaf' },
]

export const INDICATOR_KEYS = INDICATORS.map(i => i.key)

// 인프라 현황 카테고리
export const INFRA = [
	{ key: 'hospital', label: '병원·의원', icon: 'mdi-hospital-box-outline', color: '#ff9ba5', unit: '개' },
	{ key: 'park', label: '공원', icon: 'mdi-pine-tree', color: '#4fd7a6', unit: '개' },
	{ key: 'bus', label: '버스정류장', icon: 'mdi-bus-stop', color: '#6ca8ff', unit: '개' },
	{ key: 'sports', label: '체육시설', icon: 'mdi-dumbbell', color: '#ffc76e', unit: '개' },
	{ key: 'edu', label: '교육 인프라', icon: 'mdi-school-outline', color: '#b0a3ff', unit: '개' },
	{ key: 'terminal', label: '버스터미널', icon: 'mdi-bus-side', color: '#67dce8', unit: '개' },
	{ key: 'rail', label: '철도역', icon: 'mdi-train', color: '#99c8ff', unit: '개' },
	{ key: 'parking', label: '주차장', icon: 'mdi-parking', color: '#f2df86', unit: '면' },
	{ key: 'welfare', label: '노인복지시설', icon: 'mdi-heart-outline', color: '#ffb8db', unit: '개' },
]

export const SCOPES = [
  { value: 'ALL', label: provinceLabel },
  ...region.districts.map(name => ({ value: name, label: name })),
]

export function matchScope(feature, scope) {
	if (scope === 'ALL') return true
	const sggnm = feature.properties?.sggnm || ''
	return districtName(sggnm) === scope
}

export const formatFullName = shortAreaName
