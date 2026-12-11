import { region, districtName } from './region.mjs'
const files = new Map()
function loadCollection(name) {
  if (!files.has(name)) {
    const pending = fetch('/geojson/' + name + '.geojson', { credentials: 'same-origin' })
      .then(async response => {
        if (!response.ok) throw new Error('지도 경계를 불러오지 못했습니다.')
        const geometry = await response.json()
        if (geometry.type !== 'FeatureCollection' || !Array.isArray(geometry.features)) throw new Error('지도 경계 형식이 올바르지 않습니다.')
        return geometry
      })
      .catch(error => { files.delete(name); throw error })
    files.set(name, pending)
  }
  return files.get(name)
}
export const loadBoundaries = () => loadCollection(region.key + '_dong')
export const loadSigunBoundaries = () => loadCollection(region.key + '_sigun')

// 행정동명(마지막 토큰) 추출
export function dongName(feature) {
	return (feature.properties?.adm_nm || '').trim().split(' ').pop()
}

// 시군명 (청주시 4개 구는 "청주시"로 통합)
export function sigunName(feature) {
	const sgg = feature.properties?.sggnm || ''
	return districtName(sgg)
}

// 대표 폴리곤(가장 큰 외곽 링)의 좌표 평균 중심점 { lat, lng }
// 좌표 배열이 커서(행정동당 수백 점) WeakMap 으로 1회 계산 후 캐시
const _centroidCache = new WeakMap()
export function featureCentroid(feature) {
	if (_centroidCache.has(feature)) return _centroidCache.get(feature)
	const geom = feature.geometry
	let ring = null
	if (geom?.type === 'Polygon') ring = geom.coordinates[0]
	else if (geom?.type === 'MultiPolygon') {
		ring = geom.coordinates.reduce((best, poly) =>
			(!best || poly[0].length > best.length) ? poly[0] : best, null)
	}
	if (!ring || !ring.length) return null
	let x = 0, y = 0
	ring.forEach(c => { x += c[0]; y += c[1] })
	const result = { lng: x / ring.length, lat: y / ring.length }
	_centroidCache.set(feature, result)
	return result
}
