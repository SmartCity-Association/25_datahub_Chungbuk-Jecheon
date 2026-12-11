<template>
	<div ref="containerEl" class="dark-boundary-map" :class="{ 'is-clustered': clusterMarkers, 'has-compact-markers': compactMarkers }" :style="{ height }">
		<svg ref="svgEl" class="dark-map-canvas" :viewBox="`0 0 ${size.width} ${size.height}`" aria-label="행정경계 분석 지도. 방향키로 이동, 더하기와 빼기 키로 확대 및 축소할 수 있습니다." tabindex="0"
			@pointerdown="onPointerDown" @pointermove="onPointerMove" @pointerup="onPointerUp" @pointercancel="onPointerUp" @wheel.prevent="onWheel" @keydown="onMapKey">
			<g :transform="`translate(${pan.x} ${pan.y}) scale(${zoom})`">
				<path v-for="area in areas" :key="area.code" :d="area.path" fill-rule="evenodd" class="dark-map-area" :class="{ selected: selectedCode === area.code }"
					:fill="styleByCode[area.code]?.fillColor || '#1688a6'" :fill-opacity="styleByCode[area.code]?.fillOpacity ?? .78"
					:stroke="selectedCode === area.code ? '#a6f4ff' : (styleByCode[area.code]?.strokeColor || '#0b273c')"
					:stroke-width="selectedCode === area.code ? 2.5 : Math.min(styleByCode[area.code]?.strokeWeight ?? .8, 1.4)"
					tabindex="0" role="button" :aria-label="area.name" :aria-pressed="selectedCode === area.code"
					@click.stop="selectArea(area.code)" @keydown.enter.stop.prevent="$emit('select', area.code)" @keydown.space.stop.prevent="$emit('select', area.code)"
					@mouseenter="hoverCode = area.code" @mouseleave="hoverCode = null" @focus="hoverCode = area.code" @blur="hoverCode = null"><title>{{ area.name }}</title></path>
			</g>
		</svg>
		<div class="dark-map-label-layer" aria-hidden="true">
			<div v-for="(label, i) in visibleLabels" :key="i" class="dark-map-label" :style="positionStyle(label)" v-html="label.html"></div>
		</div>
		<FacilityCanvasLayer v-if="canvasMarkersVisible" :points="visibleMarkers" :width="size.width" :height="size.height" />
		<div v-else class="dark-map-marker-layer" @wheel.prevent="onWheel">
			<template v-for="marker in renderMarkers" :key="marker.markerKey">
				<button v-if="clusterMarkers && (marker.cluster || !individualMarkersVisible)" type="button"
					class="dark-map-marker dark-map-cluster" :class="{ 'is-large': marker.count >= 100 }" :style="clusterStyle(marker)"
					:data-cluster-id="marker.id" :data-display-lat="marker.displayLat" :data-display-lng="marker.displayLng"
					:title="clusterLabel(marker)" :aria-label="`${clusterLabel(marker)}, ${zoom >= maxZoom ? '시설 목록 보기' : '확대해서 보기'}`"
					@click.stop="activateCluster(marker, $event)">
					<span :class="['mdi', clusterIcon(marker)]" aria-hidden="true"></span>
					<span class="cluster-count">{{ marker.count.toLocaleString('ko-KR') }}</span>
				</button>
				<button v-else-if="marker.name" type="button" class="dark-map-marker dark-map-poi" :style="positionStyle(marker)"
					:title="marker.title || marker.name" :aria-label="marker.title || marker.name"
					:aria-describedby="markerDetails?.markerKey === marker.markerKey ? markerDetailId : undefined"
					@mouseenter="hoverMarkerKey = marker.markerKey" @mouseleave="hoverMarkerKey = null"
					@focus="focusMarkerKey = marker.markerKey" @blur="focusMarkerKey = null"
					@click.stop="focusMarkerKey = marker.markerKey" @keydown.esc.stop="clearMarkerDetails">
					<span aria-hidden="true" v-html="marker.html"></span>
				</button>
				<div v-else class="dark-map-marker" :style="positionStyle(marker)" :title="marker.title" aria-hidden="true" v-html="marker.html"></div>
			</template>
		</div>
		<div class="dark-map-controls" aria-label="지도 조작">
			<button type="button" aria-label="지도 확대" :disabled="synchronizedView ? getViewport().level <= 1 : zoom >= maxZoom" @click="setZoom(zoom * 1.4)"><span class="mdi mdi-plus" aria-hidden="true"></span></button>
			<button type="button" aria-label="지도 축소" :disabled="synchronizedView ? getViewport().level >= 14 : zoom <= 1" @click="setZoom(zoom / 1.4)"><span class="mdi mdi-minus" aria-hidden="true"></span></button>
			<button type="button" aria-label="지도 전체 보기" @click="resetView"><span class="mdi mdi-fit-to-screen-outline" aria-hidden="true"></span></button>
		</div>
		<div v-if="hoverCode && tipByCode[hoverCode]" class="dark-map-tip" v-html="tipByCode[hoverCode]"></div>
		<div v-if="markerDetails" :id="markerDetailId" class="dark-map-poi-tip" role="status">
			<strong>{{ markerDetails.name }}</strong>
			<span v-if="markerDetails.kind || markerDetails.categoryLabel">{{ markerDetails.kind || markerDetails.categoryLabel }}</span>
			<p v-if="markerDetails.address">{{ markerDetails.address }}</p>
		</div>
		<section v-if="clusterMembers.length" ref="clusterListEl" class="dark-map-cluster-list" role="dialog" aria-label="군집 시설 목록" @keydown.esc.stop="closeClusterList">
			<header><strong>{{ clusterListLabel }} {{ clusterMembers.length.toLocaleString('ko-KR') }}개</strong><button type="button" aria-label="시설 목록 닫기" @click="closeClusterList">×</button></header>
			<p class="cluster-list-hint">가까운 위치의 시설을 모두 확인할 수 있습니다.</p>
			<ul><li v-for="facility in clusterPageItems" :key="facility.id"><strong>{{ facility.name }}</strong><span>{{ facility.kind || facility.categoryLabel }}</span><p v-if="facility.address">{{ facility.address }}</p></li></ul>
			<footer v-if="clusterPageCount > 1"><button type="button" :disabled="clusterPage === 0" @click="clusterPage--">이전</button><span>{{ clusterPage + 1 }} / {{ clusterPageCount }}</span><button type="button" :disabled="clusterPage + 1 >= clusterPageCount" @click="clusterPage++">다음</button></footer>
		</section>
		<div v-if="!features.length" class="dark-map-empty">표시할 행정경계가 없습니다.</div>
		<div class="dark-map-source">행정경계 기반 분석 지도</div>
		<div class="map-distance-scale" role="status" :aria-label="`지도 축척 ${distanceScale.label}`"><span>{{ distanceScale.label }}</span><i :style="{ width: `${distanceScale.width}px` }" /></div>
		<slot />
	</div>
</template>

<script setup>
import { region } from '@/utils/region.mjs'
import { computed, nextTick, onMounted, onBeforeUnmount, reactive, ref, shallowRef, useId, watch } from 'vue'
import { clusterMapPoints, markerRegionKey, cachedGeographicClusterLayout, mapResolutionLevel, mapLevelResolution, mapDistanceScale, visibleMapPoint } from '@/utils/mapMarkerClusters'
import FacilityCanvasLayer from '@/components/map/FacilityCanvasLayer.vue'

const props = defineProps({
	features: { type: Array, default: () => [] },
	styleByCode: { type: Object, default: () => ({}) },
	tipByCode: { type: Object, default: () => ({}) },
	overlays: { type: Array, default: () => [] },
	markers: { type: Array, default: () => [] },
	selectedCode: { type: String, default: null },
	codeProperty: { type: String, default: 'adm_cd' },
	height: { type: String, default: '560px' },
	maxZoom: { type: Number, default: 12 },
	clusterMarkers: { type: Boolean, default: false },
	maxMarkerMetersPerPixel: { type: Number, default: Infinity },
	compactMarkers: { type: Boolean, default: false },
	stableClusters: { type: Boolean, default: false },
	synchronizedView: { type: Boolean, default: false },
	viewport: { type: Object, default: null },
})
const emit = defineEmits(['select', 'zoom-change', 'marker-visibility', 'reset-view', 'view-change'])
const containerEl = ref(null)
const svgEl = ref(null)
const hoverCode = ref(null)
const hoverMarkerKey = ref(null)
const focusMarkerKey = ref(null)
const markerDetailId = `dark-map-poi-${useId()}`
const clusterMembers = shallowRef([])
const clusterPage = ref(0)
const clusterListLabel = ref('시설')
const clusterListEl = ref(null)
const clusterPageCount = computed(() => Math.ceil(clusterMembers.value.length / 20))
const clusterPageItems = computed(() => clusterMembers.value.slice(clusterPage.value * 20, (clusterPage.value + 1) * 20))
let clusterTrigger = null
const zoom = ref(1)
const pan = reactive({ x: 0, y: 0 })
const size = reactive({ width: 1000, height: 800 })
let observer
let viewInitialized = false
let drag = null
let dragged = false
let gestureFrame = null
let queuedPan = null
let queuedWheel = null
const mercator = (lng, lat) => [Number(lng) * Math.PI / 180, -Math.log(Math.tan(Math.PI / 4 + Number(lat) * Math.PI / 360))]
function ringsOf(feature) {
	const geometry = feature.geometry
	if (geometry?.type === 'Polygon') return geometry.coordinates
	if (geometry?.type === 'MultiPolygon') return geometry.coordinates.flat()
	return []
}
// Project geometry only when the feature scope or available size changes; style updates reuse paths.
const geometry = computed(() => props.features.map(feature => ({
	code: feature.properties?.[props.codeProperty] || feature.properties?.adm_cd,
	name: feature.properties?.adm_nm || '행정구역',
	rings: ringsOf(feature).map(ring => ring.map(point => mercator(point[0], point[1]))),
})))
const projection = computed(() => {
	let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
	geometry.value.forEach(area => area.rings.forEach(ring => ring.forEach(([x, y]) => {
		minX = Math.min(minX, x); maxX = Math.max(maxX, x)
		minY = Math.min(minY, y); maxY = Math.max(maxY, y)
	})))
	if (!Number.isFinite(minX)) return { scale: 1, x: 0, y: 0 }
	const scale = Math.min((size.width - 100) / (maxX - minX || 1), (size.height - 90) / (maxY - minY || 1))
	return { scale, x: (size.width - (maxX - minX) * scale) / 2 - minX * scale, y: (size.height - (maxY - minY) * scale) / 2 - minY * scale }
})
function project(point) { const p = projection.value; return [point[0] * p.scale + p.x, point[1] * p.scale + p.y] }
const areas = computed(() => geometry.value.map(area => ({ ...area, path: area.rings.map(ring => ring.map((point, i) => {
	const [x, y] = project(point)
	return `${i ? 'L' : 'M'}${x.toFixed(2)},${y.toFixed(2)}`
}).join('') + 'Z').join('') })))
function screenPoint(item) {
	const [x, y] = project(mercator(item.lng, item.lat))
	return { ...item, x: x * zoom.value + pan.x, y: y * zoom.value + pan.y }
}
function inView(item) { return item.x > 20 && item.x < size.width - 20 && item.y > 20 && item.y < size.height - 20 }
const visibleLabels = computed(() => {
	const accepted = []
	// Avoid unreadable label piles in dense urban areas; more labels become visible on zoom.
	for (const label of props.overlays.map(screenPoint).filter(inView)) {
		if (props.clusterMarkers && renderMarkers.value.some(marker => Math.abs((marker.displayX ?? marker.x) - label.x) < 66 && Math.abs((marker.displayY ?? marker.y) - label.y) < 40)) continue
		if (!accepted.some(other => Math.abs(other.x - label.x) < 82 && Math.abs(other.y - label.y) < 45)) accepted.push(label)
	}
	return accepted
})
// Geographic projection depends only on the data, feature scope and map size.
// Panning and zooming reuse it instead of repeating Mercator work for every POI.
const projectedMarkers = computed(() => props.markers.map((marker, index) => {
	const [x, y] = project(mercator(marker.lng, marker.lat))
	const id = marker.id ?? `m${index}`
	return { ...marker, id, markerKey: id, x, y }
}))
// A city scope and the province scope have different starting scales. Ground
// resolution makes the individual-icon threshold independent of viewport width.
const metersPerPixel = computed(() => {
	const pixelsPerRadian = projection.value.scale * zoom.value
	const centerY = (size.height / 2 - pan.y - projection.value.y * zoom.value) / pixelsPerRadian
	const latitude = 2 * Math.atan(Math.exp(-centerY)) - Math.PI / 2
	return 6371008.8 * Math.cos(latitude) / pixelsPerRadian
})
const distanceScale = computed(() => mapDistanceScale(metersPerPixel.value))
function getViewport() {
	const pixelsPerRadian = projection.value.scale * zoom.value
	const x = (size.width / 2 - pan.x - projection.value.x * zoom.value) / pixelsPerRadian
	const y = (size.height / 2 - pan.y - projection.value.y * zoom.value) / pixelsPerRadian
	return { lng: x * 180 / Math.PI, lat: (2 * Math.atan(Math.exp(-y)) - Math.PI / 2) * 180 / Math.PI,
		metersPerPixel: metersPerPixel.value, level: mapResolutionLevel(metersPerPixel.value) }
}
function restoreViewport(view) {
	if (!view || ![view.lng, view.lat, view.metersPerPixel].every(Number.isFinite) || view.metersPerPixel <= 0) return
	const level = Number.isFinite(view.level) ? view.level : mapResolutionLevel(view.metersPerPixel)
	const resolution = props.synchronizedView ? mapLevelResolution(level) : view.metersPerPixel
	zoom.value = 6371008.8 * Math.cos(view.lat * Math.PI / 180) / resolution / projection.value.scale
	const [x, y] = project(mercator(view.lng, view.lat))
	pan.x = size.width / 2 - x * zoom.value; pan.y = size.height / 2 - y * zoom.value
	emit('zoom-change', zoom.value)
}
// The latitude used to choose a cluster level is fixed, so north/south panning
// cannot move a world grid across a zoom threshold either.
const geographicLevel = computed(() => mapResolutionLevel(6371008.8 * Math.cos(region.referenceLatitude * Math.PI / 180) / (projection.value.scale * zoom.value)))
const geographicLayout = computed(() => props.stableClusters ? cachedGeographicClusterLayout(props.markers) : null)
const geographicMarkers = computed(() => geographicLayout.value?.get(geographicLevel.value) || [])
// Keep 2km views grouped; from 1km Canvas paints every visible facility.
// The DOM budget must never merge them back into clusters at this scale.
const INDIVIDUAL_MARKER_METERS_PER_PIXEL = 1000 / 60
const CLUSTER_MARKER_METERS_PER_PIXEL = 2000 / 60
const clusterRegionBy = computed(() => metersPerPixel.value <= CLUSTER_MARKER_METERS_PER_PIXEL ? 'admCode' : undefined)
const markerMode = computed(() => {
	if (!props.clusterMarkers) return 'individual'
	if (metersPerPixel.value > props.maxMarkerMetersPerPixel) return 'overview'
	return metersPerPixel.value <= INDIVIDUAL_MARKER_METERS_PER_PIXEL ? 'individual' : 'cluster'
})
const individualMarkersVisible = computed(() => !props.clusterMarkers || metersPerPixel.value <= INDIVIDUAL_MARKER_METERS_PER_PIXEL)
const canvasMarkersVisible = computed(() => props.clusterMarkers && markerMode.value === 'individual')
// The DOM budget applies only to broad-view cluster buttons.
const markerRenderBudget = computed(() => props.compactMarkers
	? Math.min(36, Math.max(12, Math.floor(size.width * size.height / 10000)))
	: Math.min(120, Math.max(9, Math.floor(size.width * size.height / 3600))))
const visibleMarkers = computed(() => {
	if (markerMode.value === 'overview') return []
	if (props.clusterMarkers) {
		if (canvasMarkersVisible.value) {
			const visible = []
			for (const marker of projectedMarkers.value) {
				const x = marker.x * zoom.value + pan.x, y = marker.y * zoom.value + pan.y
				if (visibleMapPoint({ x, y }, size.width, size.height, props.stableClusters ? 10 : 12)) {
					visible.push({ ...marker, x, y, cluster: false, count: 1 })
				}
			}
			return visible
		}
		if (props.stableClusters) return geographicMarkers.value.map(marker => {
			const display = screenPoint({ lng: marker.displayLng, lat: marker.displayLat })
			return { ...screenPoint(marker), markerKey: marker.id, displayX: display.x, displayY: display.y }
		}).filter(marker => visibleMapPoint({ x: marker.displayX, y: marker.displayY }, size.width, size.height, 20))
		return clusterMapPoints(projectedMarkers.value, {
			width: size.width, height: size.height, scale: zoom.value, offsetX: pan.x, offsetY: pan.y,
			cellSize: props.compactMarkers ? 96 : 72, maxMarkers: markerRenderBudget.value, padding: 20,
			groupBy: 'category', regionBy: clusterRegionBy.value,
		}).map(marker => ({ ...marker, markerKey: marker.id }))
	}
	const visible = []
	const scale = zoom.value, offsetX = pan.x, offsetY = pan.y
	const right = size.width - 20, bottom = size.height - 20
	for (const marker of projectedMarkers.value) {
		const x = marker.x * scale + offsetX, y = marker.y * scale + offsetY
		if (x > 20 && x < right && y > 20 && y < bottom) visible.push({ ...marker, x, y })
	}
	return visible
})
function placeClusterBubbles(markers) {
	const placed = markers.map(marker => ({ ...marker, displayX: marker.x, displayY: marker.y }))
	const bubbles = placed.filter(marker => marker.cluster || !individualMarkersVisible.value)
	const individuals = individualMarkersVisible.value ? placed.filter(marker => !marker.cluster) : []
	const radiusOf = marker => props.compactMarkers ? (marker.count >= 100 ? 18 : 16) : (marker.count >= 100 ? 22 : 19)
	const legendLeft = size.width - Math.min(280, size.width - 24)
	const keepInView = marker => {
		const inset = radiusOf(marker) + 3
		marker.displayX = Math.max(inset, Math.min(size.width - inset, marker.displayX))
		marker.displayY = Math.max(inset, Math.min(size.height - inset, marker.displayY))
		// Settlement's score legend occupies the lower-right corner. Reserve
		// space for it only in bubble placement; real coordinates stay intact.
		if (marker.displayX + inset > legendLeft && marker.displayY + inset > size.height - 60) {
			marker.displayY = Math.max(inset, size.height - 60 - inset)
		}
	}
	// Individual icons are fixed geographic anchors. A spatial index avoids
	// comparing every search candidate with all markers during pan/zoom frames.
	const occupied = new Map(), bucketSize = 64
	const occupy = (marker, radius, bubble) => {
		const key = `${Math.floor(marker.displayX / bucketSize)}:${Math.floor(marker.displayY / bucketSize)}`
		if (!occupied.has(key)) occupied.set(key, [])
		occupied.get(key).push({ x: marker.displayX, y: marker.displayY, radius, bubble })
	}
	individuals.forEach(marker => occupy(marker, 12, false))
	const isAvailable = (x, y, radius) => {
		const inset = radius + 3
		if (x < inset || x > size.width - inset || y < inset || y > size.height - inset) return false
		if (x + inset > legendLeft && y + inset > size.height - 60) return false
		const reach = radius + 22 + 5
		for (let col = Math.floor((x - reach) / bucketSize); col <= Math.floor((x + reach) / bucketSize); col++) {
			for (let row = Math.floor((y - reach) / bucketSize); row <= Math.floor((y + reach) / bucketSize); row++) {
				const neighbors = occupied.get(`${col}:${row}`)
				if (!neighbors) continue
				for (const other of neighbors) {
					const minimum = radius + other.radius + (other.bubble ? 5 : 3)
					if ((x - other.x) ** 2 + (y - other.y) ** 2 < minimum ** 2) return false
				}
			}
		}
		return true
	}
	// Compact settlement bubbles search only near their true centers, so a broad
	// geographic cluster cannot drift across the map to fill an unrelated gap.
	const slotStep = props.compactMarkers ? 8 : Math.max(8, Math.ceil(Math.sqrt(size.width * size.height / 1200)))
	const maxDisplacement = props.compactMarkers ? 96 : Infinity
	for (const marker of bubbles) {
		keepInView(marker)
		const radius = radiusOf(marker), inset = radius + 3
		if (!isAvailable(marker.displayX, marker.displayY, radius)) {
			let nearestDistance = Infinity, nearestX = marker.displayX, nearestY = marker.displayY
			for (let y = Math.max(inset, marker.y - maxDisplacement); y <= Math.min(size.height - inset, marker.y + maxDisplacement); y += slotStep) {
				for (let x = Math.max(inset, marker.x - maxDisplacement); x <= Math.min(size.width - inset, marker.x + maxDisplacement); x += slotStep) {
					const distance = (x - marker.x) ** 2 + (y - marker.y) ** 2
					if (distance > maxDisplacement ** 2 || distance >= nearestDistance || !isAvailable(x, y, radius)) continue
					nearestDistance = distance; nearestX = x; nearestY = y
				}
			}
			marker.displayX = nearestX; marker.displayY = nearestY
		}
		occupy(marker, radius, true)
	}
	return placed
}
// Avoid both bubble placement and per-facility DOM creation for the canvas path.
const renderMarkers = computed(() => canvasMarkersVisible.value ? [] : props.clusterMarkers && !props.stableClusters ? placeClusterBubbles(visibleMarkers.value) : visibleMarkers.value)
const markerDetails = computed(() => {
	const key = hoverMarkerKey.value ?? focusMarkerKey.value
	return key == null ? null : visibleMarkers.value.find(marker => marker.markerKey === key && marker.name) || null
})
function clearMarkerDetails() { hoverMarkerKey.value = null; focusMarkerKey.value = null }
function closeClusterList() {
	clusterMembers.value = []
	clusterPage.value = 0
	clusterListLabel.value = '시설'
	if (clusterTrigger?.isConnected) clusterTrigger.focus()
	clusterTrigger = null
}
async function activateCluster(marker, event) {
	clearMarkerDetails()
	if (zoom.value < props.maxZoom) {
		const center = { x: marker.x, y: marker.y }
		setZoom(Math.min(zoom.value * 2, props.maxZoom), center)
		pan.x += size.width / 2 - center.x
		pan.y += size.height / 2 - center.y
		await nextTick()
		svgEl.value?.focus({ preventScroll: true })
		return
	}
	const west = ((marker.minX ?? marker.x) - pan.x) / zoom.value
	const east = ((marker.maxX ?? marker.x) - pan.x) / zoom.value
	const north = ((marker.minY ?? marker.y) - pan.y) / zoom.value
	const south = ((marker.maxY ?? marker.y) - pan.y) / zoom.value
	const epsilon = 1e-8
	clusterMembers.value = marker.geographic ? marker.members : projectedMarkers.value.filter(point => point.category === marker.category && (!marker.regionBy || markerRegionKey(point, marker.regionBy) === marker.regionKey) && point.x >= west - epsilon && point.x <= east + epsilon && point.y >= north - epsilon && point.y <= south + epsilon)
	clusterPage.value = 0
	clusterListLabel.value = marker.categoryLabel || marker.category || '시설'
	clusterTrigger = event?.currentTarget || null
	await nextTick()
	clusterListEl.value?.querySelector('button')?.focus()
}
function positionStyle(item) { return { left: `${(item.displayX ?? item.x) / size.width * 100}%`, top: `${(item.displayY ?? item.y) / size.height * 100}%` } }
function clusterStyle(marker) {
	const color = /^#[0-9a-f]{6}$/i.test(marker.color || '') ? marker.color : '#66d7f0'
	return { ...positionStyle(marker), '--cluster-color': color }
}
function clusterIcon(marker) { return /^mdi-[a-z0-9-]+$/.test(marker.icon || '') ? marker.icon : 'mdi-map-marker' }
function clusterLabel(marker) { return `${marker.categoryLabel || marker.category || '시설'} ${marker.count.toLocaleString('ko-KR')}개` }
function setZoom(value, anchor = { x: size.width / 2, y: size.height / 2 }) {
	cancelQueuedGestures()
	if (clusterMembers.value.length) closeClusterList()
	// Resizing may place the relative zoom outside its usual limits while keeping
	// the same ground scale. Allow a smooth return from that preserved view.
	const previous = zoom.value
	let next = Math.max(Math.min(1, previous), Math.min(Math.max(props.maxZoom, previous), value))
	if (props.synchronizedView && value !== previous) {
		const desired = Math.log2(metersPerPixel.value * previous / value) + 3
		const level = Math.max(1, Math.min(14, value > previous ? Math.floor(desired + 1e-8) : Math.ceil(desired - 1e-8)))
		next = previous * metersPerPixel.value / mapLevelResolution(level)
	}
	const ratio = next / zoom.value
	pan.x = anchor.x - (anchor.x - pan.x) * ratio
	pan.y = anchor.y - (anchor.y - pan.y) * ratio
	zoom.value = next
	if (!props.synchronizedView && next === 1 && previous >= 1) { pan.x = 0; pan.y = 0 }
	emit('zoom-change', next)
}
function fitBounds() {
	cancelQueuedGestures(); closeClusterList(); clearMarkerDetails(); zoom.value = 1; pan.x = 0; pan.y = 0; hoverCode.value = null
	if (props.synchronizedView) {
		const view = getViewport()
		restoreViewport({ ...view, level: Math.max(1, Math.min(14, Math.ceil(Math.log2(view.metersPerPixel) + 3))) })
	}
	emit('zoom-change', zoom.value)
}
function resetView() { fitBounds(); emit('reset-view') }
function zoomToFacilities() {
	if (metersPerPixel.value <= INDIVIDUAL_MARKER_METERS_PER_PIXEL) return
	// A tiny margin avoids a floating-point roundoff leaving the 1km boundary clustered.
	setZoom(zoom.value * metersPerPixel.value / INDIVIDUAL_MARKER_METERS_PER_PIXEL * (1 + 1e-9))
}
function zoomToClusters() {
	if (!props.clusterMarkers || markerMode.value === 'cluster') return
	// Also allow a small dong whose fitted view is already individual to zoom out.
	const target = zoom.value * metersPerPixel.value / CLUSTER_MARKER_METERS_PER_PIXEL
	if (props.synchronizedView) { restoreViewport({ ...getViewport(), level: 8 }); return }
	if (target < 1) {
		const ratio = target / zoom.value
		cancelQueuedGestures(); closeClusterList(); clearMarkerDetails()
		pan.x = size.width / 2 - (size.width / 2 - pan.x) * ratio
		pan.y = size.height / 2 - (size.height / 2 - pan.y) * ratio
		zoom.value = target
		emit('zoom-change', target)
	} else setZoom(target)
}
function resizeMap(width, height) {
	if (!(width > 0 && height > 0)) return
	width = Math.max(160, width); height = Math.max(160, height)
	if (width === size.width && height === size.height) return
	cancelQueuedGestures()
	drag = null
	const wasFit = zoom.value === 1 && pan.x === 0 && pan.y === 0
	const previous = projection.value
	const pixelsPerRadian = previous.scale * zoom.value
	const centerX = (size.width / 2 - pan.x - previous.x * zoom.value) / pixelsPerRadian
	const centerY = (size.height / 2 - pan.y - previous.y * zoom.value) / pixelsPerRadian
	size.width = width; size.height = height
	if (wasFit) { fitBounds(); return }
	// Projection is fitted to the new card size; compensate with zoom and pan to
	// preserve the geographic center and ground resolution of an explored view.
	const next = projection.value
	zoom.value = pixelsPerRadian / next.scale
	pan.x = width / 2 - (centerX * next.scale + next.x) * zoom.value
	pan.y = height / 2 - (centerY * next.scale + next.y) * zoom.value
	emit('zoom-change', zoom.value)
}
function focusFeature(code) {
	const area = geometry.value.find(item => item.code === code)
	if (!area) return
	const points = area.rings.flat().map(project)
	const xs = points.map(point => point[0]), ys = points.map(point => point[1])
	const left = Math.min(...xs), right = Math.max(...xs), top = Math.min(...ys), bottom = Math.max(...ys)
	setZoom(Math.min((size.width - 120) / (right - left || 1), (size.height - 120) / (bottom - top || 1)))
	pan.x = size.width / 2 - (left + right) / 2 * zoom.value
	pan.y = size.height / 2 - (top + bottom) / 2 * zoom.value
}
function selectArea(code) { if (!dragged) emit('select', code) }
function localPoint(event) {
	const bounds = svgEl.value.getBoundingClientRect()
	return { x: (event.clientX - bounds.left) * size.width / bounds.width, y: (event.clientY - bounds.top) * size.height / bounds.height }
}
function onPointerDown(event) {
	if (event.button !== 0) return
	cancelQueuedGestures()
	dragged = false
	drag = { point: localPoint(event), x: pan.x, y: pan.y, pointerId: event.pointerId }
}
function onPointerMove(event) {
	if (!drag) return
	if (event.pointerId !== drag.pointerId) return
	if (!(event.buttons & 1)) { drag = null; return }
	const point = localPoint(event)
	const dx = point.x - drag.point.x, dy = point.y - drag.point.y
	if (Math.abs(dx) + Math.abs(dy) > 5) { dragged = true; svgEl.value.setPointerCapture(event.pointerId) }
	if (dragged) {
		const position = { x: drag.x + dx, y: drag.y + dy }
		if (props.clusterMarkers) { queuedPan = position; queueGestureFrame() }
		else { pan.x = position.x; pan.y = position.y }
		hoverCode.value = null
	}
}
function onPointerUp(event) {
	if (gestureFrame != null) { cancelAnimationFrame(gestureFrame); flushGestureFrame() }
	if (svgEl.value.hasPointerCapture(event.pointerId)) svgEl.value.releasePointerCapture(event.pointerId)
	drag = null
}
function flushGestureFrame() {
	gestureFrame = null
	const position = queuedPan, wheel = queuedWheel
	queuedPan = null
	queuedWheel = null
	if (position) { pan.x = position.x; pan.y = position.y }
	if (wheel) setZoom(wheel.value, wheel.anchor)
}
function queueGestureFrame() { if (gestureFrame == null) gestureFrame = requestAnimationFrame(flushGestureFrame) }
function cancelQueuedGestures() {
	if (gestureFrame != null) cancelAnimationFrame(gestureFrame)
	gestureFrame = null
	queuedPan = null
	queuedWheel = null
}
function onWheel(event) {
	const factor = event.deltaY < 0 ? 1.12 : 1 / 1.12
	if (!props.clusterMarkers) { setZoom(zoom.value * factor, localPoint(event)); return }
	queuedWheel = { value: (queuedWheel?.value ?? zoom.value) * factor, anchor: localPoint(event) }
	queueGestureFrame()
}
function onMapKey(event) {
	const actions = { ArrowLeft: () => { pan.x += 40 }, ArrowRight: () => { pan.x -= 40 }, ArrowUp: () => { pan.y += 40 }, ArrowDown: () => { pan.y -= 40 }, '+': () => setZoom(zoom.value * 1.4), '=': () => setZoom(zoom.value * 1.4), '-': () => setZoom(zoom.value / 1.4), Home: resetView }
	if (actions[event.key]) { event.preventDefault(); actions[event.key]() }
}
watch(() => props.features, fitBounds)
watch(() => props.viewport, view => { if (viewInitialized) restoreViewport(view) })
watch(() => [zoom.value, pan.x, pan.y], () => { if (props.synchronizedView) emit('view-change', getViewport()) })
watch(() => props.markers, () => { closeClusterList(); clearMarkerDetails() })
watch(() => ({
	mode: markerMode.value, totalCount: props.markers.length,
	visibleCount: visibleMarkers.value.reduce((count, marker) => count + (marker.count ?? 1), 0),
	markerCount: visibleMarkers.value.length,
}), display => emit('marker-visibility', display), { immediate: true })
watch(clusterPage, async () => { await nextTick(); const list = clusterListEl.value?.querySelector('ul'); if (list) list.scrollTop = 0 })
onMounted(() => {
	observer = new ResizeObserver(entries => {
		const { width, height: measuredHeight } = entries[0].contentRect
		resizeMap(width, measuredHeight)
		if (!viewInitialized) {
			if (props.viewport) restoreViewport(props.viewport)
			else if (props.synchronizedView) fitBounds()
			viewInitialized = true
		}
	})
	observer.observe(containerEl.value)
})
onBeforeUnmount(() => { observer?.disconnect(); cancelQueuedGestures() })
defineExpose({ fitBounds, focusFeature, zoomToFacilities, zoomToClusters, getViewport, restoreViewport })
</script>

<style scoped lang="scss">
.dark-boundary-map { position: relative; min-height: 320px; width: 100%; overflow: hidden; border-radius: 14px; background: #10283d; }
.map-distance-scale { position: absolute; left: 14px; bottom: 12px; z-index: 3; display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 5px 8px; color: #e6f5ff; background: #10283de8; border-radius: 4px; font-size: 12px; line-height: 1.2; pointer-events: none; i { display: block; height: 6px; border: solid currentColor; border-width: 0 2px 2px; } }
.dark-map-canvas { width: 100%; height: 100%; display: block; touch-action: none; cursor: grab; &:active { cursor: grabbing; } }
.dark-map-area { vector-effect: non-scaling-stroke; cursor: pointer; transition: fill .18s, fill-opacity .18s; &:hover, &:focus-visible { stroke: #7ceaff; stroke-width: 2; outline: none; filter: brightness(1.2); } }
// At street scale an SVG blur would grow with the entire province geometry.
// Cluster maps retain the non-scaling highlight stroke without a filter surface.
.dark-boundary-map.is-clustered .dark-map-area { filter: none; }
// Native SVG focus rings scale with map zoom; keyboard focus uses the non-scaling polygon stroke above.
.dark-map-canvas .dark-map-area:focus { outline: none; }
.dark-map-label-layer, .dark-map-marker-layer { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }
.dark-map-label { position: absolute; transform: translate(-50%, -50%); border: 1px solid #70dcff66; border-radius: 7px; padding: 3px 7px; color: #f3fbff; background: #152536; font-size: 13px; line-height: 1.35; text-align: center; white-space: nowrap; box-shadow: 0 5px 14px #0006; font-weight: 600; }
.dark-map-marker { position: absolute; transform: translate(-50%, -50%); }
.dark-map-poi { pointer-events: auto; display: block; border: 0; padding: 0; border-radius: 50%; background: transparent; color: inherit; font: inherit; line-height: 1; cursor: pointer; &:focus-visible { outline: 2px solid #b4f6ff; outline-offset: 3px; z-index: 2; } }
.dark-map-cluster { pointer-events: auto; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; width: 38px; height: 38px; padding: 0; border: 2px solid var(--cluster-color, #66d7f0); border-radius: 50%; background: color-mix(in srgb, var(--cluster-color, #66d7f0) 24%, #092539); color: #f2fcff; font-size: 13px; font-weight: 750; line-height: 1; box-shadow: 0 2px 5px #0003; cursor: pointer; .mdi { color: var(--cluster-color, #66d7f0); font-size: 13px; line-height: 13px; } .cluster-count { line-height: 13px; } &.is-large { width: 44px; height: 44px; } &:hover { background: color-mix(in srgb, var(--cluster-color, #66d7f0) 38%, #092539); } &:focus-visible { outline: 2px solid #b4f6ff; outline-offset: 4px; z-index: 2; } }
.has-compact-markers .dark-map-cluster { width: 32px; height: 32px; gap: 0; &.is-large { width: 36px; height: 36px; } }
.dark-map-cluster-list { position: absolute; top: 12px; right: 12px; z-index: 10; display: flex; flex-direction: column; width: 330px; max-width: calc(100% - 76px); max-height: calc(100% - 35px); padding: 12px; border: 1px solid #65d2f077; border-radius: 12px; background: #071d30fa; color: #d9f1ff; box-shadow: 0 14px 35px #0009;
	header { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-shrink: 0; strong { font-size: 13px; } button { border: 0; background: transparent; color: #b9dfef; font-size: 22px; line-height: 1; padding: 3px 6px; cursor: pointer; } }
	.cluster-list-hint { margin: 6px 0 10px; color: #89b0c7; font-size: 13px; }
	ul { list-style: none; min-height: 0; overflow-y: auto; margin: 0; padding: 0; scrollbar-width: thin; scrollbar-color: #38627b transparent; }
	li { padding: 9px 0; border-top: 1px solid #42779444; overflow-wrap: anywhere; strong { display: block; font-size: 13px; } span { color: #79cee5; font-size: 13px; } p { margin: 3px 0 0; color: #99bed2; font-size: 13px; line-height: 1.5; } }
	footer { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding-top: 10px; flex-shrink: 0; font-size: 13px; button { border: 1px solid #3b6c86; border-radius: 6px; padding: 5px 9px; background: #123955; color: #c8eaf8; cursor: pointer; &:disabled { opacity: .4; cursor: default; } } }
	button:focus-visible { outline: 2px solid #b4f6ff; outline-offset: 2px; }
}
.dark-map-poi-tip { position: absolute; top: 16px; right: 16px; z-index: 5; max-width: min(330px, calc(100% - 80px)); padding: 11px 14px; border: 1px solid #57cfff66; border-radius: 10px; background: #152536; color: #b1d2e5; box-shadow: 0 12px 28px #0006; pointer-events: none; overflow-wrap: anywhere; font-size: 13px; strong { display: block; margin-bottom: 3px; color: #eafaff; font-size: 13px; } span { color: #72d9f1; font-size: 13px; } p { margin: 5px 0 0; line-height: 1.5; } }
.dark-map-controls { position: absolute; left: 16px; top: 16px; display: flex; flex-direction: column; gap: 5px; button { width: 36px; height: 36px; display: grid; place-items: center; border: 1px solid #57c5ff55; border-radius: 9px; color: #bcecff; background: #0b2339; box-shadow: 0 8px 18px #0005; font-size: 21px; &:hover { background: #15445f; } &:disabled { opacity: .4; cursor: default; } &:focus-visible { outline: 2px solid #72e7ff; outline-offset: 2px; } } }
.dark-map-tip { position: absolute; z-index: 6; top: 16px; left: 64px; max-width: calc(100% - 90px); box-sizing: border-box; padding: 10px 12px; color: #f1f5f9; background: #152536; border: 1px solid #64798c; border-radius: 6px; box-shadow: 0 2px 8px #0003; pointer-events: none; font-size: 13px; line-height: 1.55; overflow-wrap: anywhere; :deep(*) { font-size: 13px !important; color: inherit !important; line-height: inherit !important; white-space: normal !important; } :deep(> div) { padding: 0 !important; min-width: 0 !important; } }
.dark-boundary-map.is-clustered .dark-map-tip { padding: 12px 16px; font-size: 13px; line-height: 1.6; overflow-wrap: anywhere; :deep(strong) { display: inline-block; margin-bottom: 3px; } }
.dark-boundary-map.is-clustered .dark-map-controls, .dark-boundary-map.is-clustered .dark-map-tip, .dark-boundary-map.is-clustered .dark-map-source { z-index: 3; }
.dark-map-source { position: absolute; right: 12px; bottom: 7px; color: #89a8bd; font-size: 13px; pointer-events: none; }
.dark-map-empty { position: absolute; inset: 45% 10% auto; color: #8ca8bd; text-align: center; }
</style>
