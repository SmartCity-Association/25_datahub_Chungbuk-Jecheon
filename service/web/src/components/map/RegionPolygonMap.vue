<template>
	<div class="region-polygon-map" :class="{ 'region-polygon-map--switchable': dark }">
		<template v-if="dark">
			<region-polygon-map v-if="showBaseMap" ref="baseMap" :features="features" :style-by-code="styleByCode" :tip-by-code="tipByCode" :overlays="overlays" :selected-code="selectedCode" :height="height" :synchronized-view="true" :viewport="savedViewport" @select="$emit('select', $event)" />
			<dark-boundary-map v-else ref="darkMap" :features="features" :style-by-code="styleByCode" :tip-by-code="tipByCode" :overlays="overlays" :selected-code="selectedCode" :height="height" :synchronized-view="true" :viewport="savedViewport" @select="$emit('select', $event)" />
			<div class="rp-mode" role="group" aria-label="지도 배경 선택">
				<button type="button" :aria-pressed="!showBaseMap" @click="setMapMode(false)">분석 지도</button>
				<button type="button" :aria-pressed="showBaseMap" @click="setMapMode(true)">일반 지도</button>
			</div>
		</template>
		<div v-else ref="mapEl" class="rpmap" :style="{ height }"></div>
		<div v-if="!dark && synchronizedView && ready" class="map-distance-scale rp-distance-scale" role="status" :aria-label="`지도 축척 ${distanceScale.label}`"><span>{{ distanceScale.label }}</span><i :style="{ width: `${distanceScale.width}px` }" /></div>
		<map-hover-tooltip v-if="hoverTip" :details="hoverTip" />
		<div v-if="errorMsg" class="rp-error" role="alert">
			<span class="mdi mdi-map-marker-off-outline"></span>
			<p>{{ errorMsg }}</p>
		</div>
		<div class="rp-slot">
			<slot />
		</div>
	</div>
</template>

<script>
import { region } from '@/utils/region.mjs'
// 범용 행정동 폴리곤 지도 (Kakao Maps)
// - styleByCode 로 동별 채움/테두리 색을 외부에서 주입 (히트맵/집계 색 등 자유)
// - overlays 로 점수 라벨(CustomOverlay) 표시
// - 폴리곤 클릭 시 select(adm_cd) emit → 페이지에서 드릴다운 처리
import { featureCentroid } from '@/utils/boundaries'
import { loadKakaoSdk } from '@/utils/kakaoLoader'
import { mapDistanceScale, mapLevelResolution, mapResolutionLevel } from '@/utils/mapMarkerClusters'
import { landMapLabelText, placeLandLabels } from '@/utils/landMapViewport.mjs'
import DarkBoundaryMap from './DarkBoundaryMap.vue'
import MapHoverTooltip from './MapHoverTooltip.vue'

export default {
	name: 'RegionPolygonMap',
	components: { DarkBoundaryMap, MapHoverTooltip },
	emits: ['select', 'error', 'view-change'],
	props: {
		dark: { type: Boolean, default: false },
		features: { type: Array, default: () => [] },          // GeoJSON features (그릴 대상만 필터해서 전달)
		styleByCode: { type: Object, default: () => ({}) },     // { adm_cd: {fillColor, strokeColor, fillOpacity, strokeWeight} }
		tipByCode: { type: Object, default: () => ({}) },       // { adm_cd: 'infowindow html' }
		overlays: { type: Array, default: () => [] },           // [{ lat, lng, html, zIndex }]
		selectedCode: { type: String, default: null },
		height: { type: String, default: '560px' },
		synchronizedView: { type: Boolean, default: false },
		viewport: { type: Object, default: null },
		preserveViewportOnFeaturesChange: { type: Boolean, default: false },
		declutterOverlays: { type: Boolean, default: false },
	},
	data() {
		return { ready: false, errorMsg: '', showBaseMap: false, hoverTip: null, savedViewport: null, distanceScale: mapDistanceScale(mapLevelResolution(8)) }
	},
	created() {
		this.map = null
		this._movementHandler = null
		this._idleHandler = null
		this.polyItems = []
		this.labelOverlays = []
		this._alive = true
		this._lastOverlaysRef = null
		this._resizeObserver = null
		this._labelContext = null
	},
	async mounted() {
		if (this.dark) return
		try {
			await this.loadSdk()
			if (!this._alive) return
			this.initMap()
			this.ready = true
			this.drawAll()
			if (this.viewport) this.restoreViewport(this.viewport)
			// 컨테이너 크기 변화(반응형 레이아웃) 시 지도 재배치
			if (window.ResizeObserver) {
				this._resizeObserver = new ResizeObserver(() => this.resizeMap())
				this._resizeObserver.observe(this.$refs.mapEl)
			}
		} catch (e) {
			console.error('[RegionPolygonMap] 초기화 실패:', e)
			this.errorMsg = '일반 지도를 불러오지 못했습니다. 잠시 후 다시 시도해주세요.'
			this.$emit('error', e)
		}
	},
	beforeUnmount() {
		this._alive = false
		if (this._resizeObserver) this._resizeObserver.disconnect()
		if (this.map && this._movementHandler) {
			for (const name of ['bounds_changed', 'dragstart', 'zoom_start']) kakao.maps.event.removeListener(this.map, name, this._movementHandler)
		}
		if (this.map && this._idleHandler) kakao.maps.event.removeListener(this.map, 'idle', this._idleHandler)
		this.clearPolygons()
		this.clearOverlays()
	},
	watch: {
		features() {
			const view = this.preserveViewportOnFeaturesChange ? this.getViewport() : null
			if (!this.preserveViewportOnFeaturesChange) this.savedViewport = null
			if (this.ready) this.drawAll(view)
		},
		viewport(view) { if (this.ready && view) this.restoreViewport(view) },
		// styleByCode/overlays 는 페이지 computed 가 항상 새 객체로 교체하므로 참조 감지로 충분
		styleByCode() { if (this.ready) this.restyle() },
		selectedCode() { if (this.ready) this.restyle() },
		overlays() { if (this.ready) this.drawOverlays() },
	},
	methods: {
		setMapMode(showBaseMap) {
			if (this.showBaseMap === showBaseMap) return
			this.savedViewport = this.getViewport() || this.savedViewport
			this.showBaseMap = showBaseMap
		},
		getViewport() {
			if (this.dark) return (this.showBaseMap ? this.$refs.baseMap : this.$refs.darkMap)?.getViewport() || this.savedViewport
			if (!this.map) return null
			const center = this.map.getCenter(), level = this.map.getLevel()
			return { lat: center.getLat(), lng: center.getLng(), level, metersPerPixel: mapLevelResolution(level) }
		},
		restoreViewport(view) {
			if (!view || ![view.lat, view.lng, view.metersPerPixel].every(Number.isFinite) || view.metersPerPixel <= 0) return
			if (this.dark) {
				this.savedViewport = view
				const activeMap = this.showBaseMap ? this.$refs.baseMap : this.$refs.darkMap
				activeMap?.restoreViewport(view)
				return
			}
			if (!this.map) return
			const level = Number.isFinite(view.level) ? view.level : mapResolutionLevel(view.metersPerPixel)
			this.map.setLevel(Math.max(1, Math.min(14, level)))
			this.map.setCenter(new kakao.maps.LatLng(view.lat, view.lng))
			this.updateViewport()
			if (this.declutterOverlays) this.drawOverlays(true)
		},
		updateViewport() {
			if (!this.map || !this.synchronizedView) return
			const view = this.getViewport()
			// Keep the SDK level for round trips; measure projected ground distance for the bar.
			const projection = this.map.getProjection()
			const a = projection.containerPointFromCoords(new kakao.maps.LatLng(view.lat, view.lng))
			const b = projection.containerPointFromCoords(new kakao.maps.LatLng(view.lat, view.lng + .01))
			const pixels = Math.hypot(b.x - a.x, b.y - a.y)
			const resolution = pixels > 0 ? 6371008.8 * Math.cos(view.lat * Math.PI / 180) * .01 * Math.PI / 180 / pixels : view.metersPerPixel
			this.distanceScale = mapDistanceScale(resolution)
			this.$emit('view-change', view)
		},
		resizeMap() {
			if (!this._alive || !this.map) return
			this.hoverTip = null
			const center = this.map.getCenter(), level = this.map.getLevel()
			this.map.relayout()
			this.map.setCenter(center)
			if (this.map.getLevel() !== level) this.map.setLevel(level)
			this.updateViewport()
			if (this.declutterOverlays) this.drawOverlays(true)
		},
		loadSdk() {
			/* global kakao */
			return loadKakaoSdk()
		},
		initMap() {
			this.map = new kakao.maps.Map(this.$refs.mapEl, {
				center: new kakao.maps.LatLng(...region.defaultCenter),
				level: 8,
			})
			this.map.addControl(new kakao.maps.MapTypeControl(), kakao.maps.ControlPosition.TOPRIGHT)
			this.map.addControl(new kakao.maps.ZoomControl(), kakao.maps.ControlPosition.RIGHT)
			this._movementHandler = () => { this.hoverTip = null }
			for (const name of ['bounds_changed', 'dragstart', 'zoom_start']) kakao.maps.event.addListener(this.map, name, this._movementHandler)
			this._idleHandler = () => {
				this.updateViewport()
				if (this.declutterOverlays) this.drawOverlays(true)
			}
			kakao.maps.event.addListener(this.map, 'idle', this._idleHandler)
		},
		toLatLng(coord) {
			return new kakao.maps.LatLng(Number(coord[1]), Number(coord[0]))
		},
		geometryPaths(geometry) {
			if (!geometry) return []
			if (geometry.type === 'Polygon') return [geometry.coordinates.map(r => r.map(this.toLatLng))]
			if (geometry.type === 'MultiPolygon') return geometry.coordinates.map(p => p.map(r => r.map(this.toLatLng)))
			return []
		},
		styleFor(code, hover = false) {
			const s = this.styleByCode[code] || {}
			const selected = this.selectedCode === code
			const preserveHighlight = !!(s.highlighted && s.strokeColor)
			const highlightedWeight = (Number(s.strokeWeight) || 1.4) + 1
			return {
				strokeWeight: selected ? (preserveHighlight ? Math.max(4, highlightedWeight) : 4) : (hover ? (preserveHighlight ? Math.max(3, highlightedWeight) : 3) : (s.strokeWeight ?? 1.4)),
				strokeColor: preserveHighlight ? s.strokeColor : selected ? '#1E1B4B' : (hover ? '#1E1B4B' : (s.strokeColor ?? '#7c5cbf')),
				strokeOpacity: selected || hover ? 1 : (s.strokeOpacity ?? 0.75),
				fillColor: s.fillColor ?? '#EDE9FE',
				fillOpacity: selected ? 0.88 : (hover ? 0.8 : (s.fillOpacity ?? 0.62)),
				zIndex: selected ? 60 : (hover ? 20 : (s.zIndex ?? 3)),
			}
		},
		clearPolygons() {
			this.polyItems.forEach(it => it.polygon.setMap(null))
			this.polyItems = []
		},
		clearOverlays() {
			this.labelOverlays.forEach(o => o.setMap(null))
			this.labelOverlays = []
		},
		drawAll(preservedView = null) {
			this.clearPolygons()
			this.hoverTip = null
			const map = this.map
			this.features.forEach(feature => {
				const code = feature.properties?.adm_cd
				this.geometryPaths(feature.geometry).forEach(path => {
					const polygon = new kakao.maps.Polygon({ map, path, ...this.styleFor(code) })
					this.polyItems.push({ code, polygon })

					kakao.maps.event.addListener(polygon, 'mouseover', event => {
						polygon.setOptions(this.styleFor(code, true))
						this.showTip(feature, code, event)
					})
					kakao.maps.event.addListener(polygon, 'mousemove', event => this.showTip(feature, code, event))
					kakao.maps.event.addListener(polygon, 'mouseout', () => {
						polygon.setOptions(this.styleFor(code, false))
						this.hoverTip = null
					})
					kakao.maps.event.addListener(polygon, 'click', () => this.$emit('select', code))
				})
			})
			if (preservedView) this.restoreViewport(preservedView)
			else this.fitBounds()
			this.drawOverlays()
		},
		restyle() {
			this.hoverTip = null
			this.polyItems.forEach(it => it.polygon.setOptions(this.styleFor(it.code, false)))
			if (this.declutterOverlays) this.drawOverlays(true)
		},
		drawOverlays(force = false) {
			// drawAll 이 이미 현재 overlays 로 그렸으면 watcher 재호출 스킵 (이중 생성 방지)
			if (!force && this._lastOverlaysRef === this.overlays && this.labelOverlays.length) return
			this._lastOverlaysRef = this.overlays
			this.clearOverlays()
			const map = this.map
			let visible = this.overlays
			if (this.declutterOverlays) {
				this._labelContext ||= document.createElement('canvas').getContext('2d')
				if (this._labelContext) this._labelContext.font = '600 13px "Noto Sans KR", sans-serif'
				const projection = map.getProjection(), { clientWidth: width, clientHeight: height } = this.$refs.mapEl
				const candidates = this.overlays.filter(ov => !this.styleByCode[ov.code]?.hidden && [ov.lat, ov.lng].every(Number.isFinite)).map((ov, order) => {
					const text = landMapLabelText(ov), point = projection.containerPointFromCoords(new kakao.maps.LatLng(ov.lat, ov.lng))
					return { ...ov, text, order, x: point.x, y: point.y, width: (this._labelContext?.measureText(text).width || text.length * 13) + 18,
						priority: (ov.code === this.selectedCode ? 1000000 : this.styleByCode[ov.code]?.highlighted ? 100000 : 0) + (Number(ov.priority) || 0) }
				}).filter(ov => ov.text)
				visible = placeLandLabels(candidates, width, height)
			}
			visible.forEach(ov => {
				const el = document.createElement('div')
				el.className = 'rp-label'
				if (ov.text != null) el.textContent = ov.text
				else el.innerHTML = ov.html
				if (ov.color) el.style.color = ov.color
				const overlay = new kakao.maps.CustomOverlay({
					map,
					position: new kakao.maps.LatLng(ov.lat, ov.lng),
					content: el,
					yAnchor: 0.5,
					zIndex: ov.zIndex ?? 40,
				})
				this.labelOverlays.push(overlay)
			})
		},
		showTip(feature, code, event) {
			const html = this.tipByCode[code]
			if (!html) { this.hoverTip = null; return }
			const center = event?.latLng ? null : featureCentroid(feature)
			const position = event?.latLng || (center && new kakao.maps.LatLng(center.lat, center.lng))
			if (!position) return
			const point = this.map.getProjection().containerPointFromCoords(position)
			const { clientWidth: width, clientHeight: height } = this.$refs.mapEl
			this.hoverTip = { html, x: point.x, y: point.y, width, height }
		},
		extendBounds(bounds, polygon) {
			const walk = (node) => {
				if (!node) return
				if (node instanceof kakao.maps.LatLng) bounds.extend(node)
				else if (Array.isArray(node)) node.forEach(walk)
			}
			walk(polygon.getPath())
		},
		fitBounds() {
			if (this.dark) {
				this.savedViewport = null
				const activeMap = this.showBaseMap ? this.$refs.baseMap : this.$refs.darkMap
				activeMap?.fitBounds()
				return
			}
			if (!this.polyItems.length) return
			const bounds = new kakao.maps.LatLngBounds()
			this.polyItems.forEach(it => this.extendBounds(bounds, it.polygon))
			if (!bounds.isEmpty()) this.map.setBounds(bounds, 20, 20, 20, 20)
			this.updateViewport()
		},
	},
}
</script>

<style lang="scss">
.region-polygon-map {
	position: relative;
	width: 100%;
	> .region-polygon-map { height: 100%; }
	&--switchable > .dark-boundary-map > .map-distance-scale { left: auto; right: 14px; bottom: 44px; }
	.rp-distance-scale {
		position: absolute; right: 14px; bottom: 44px; z-index: 3;
		display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 5px 8px;
		color: #e6f5ff; background: #10283de8; border-radius: 4px; font-size: 12px; line-height: 1.2; pointer-events: none;
		i { display: block; height: 6px; border: solid currentColor; border-width: 0 2px 2px; }
	}
	.rp-mode {
		position: absolute; right: 12px; top: 12px; z-index: 5; display: flex; padding: 3px; gap: 3px;
		background: #152536; border: 1px solid #57c5ff55; border-radius: 9px;
		button { padding: 5px 9px; font-size: 13px; color: #9db7c8; border: 0; border-radius: 6px; background: transparent; cursor: pointer;
			&[aria-pressed='true'] { background: #1976ad; color: #fff; }
		}
	}
	.rpmap {
		width: 100%;
		border-radius: 12px;
		background: #e9edf5;
	}
	@media (max-width: 767px) {
		.rpmap { height: 420px !important; }
	}
	.rp-slot {
		> * { position: absolute; z-index: 5; }
	}
	.rp-error {
		position: absolute;
		inset: 0;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 6px;
		background: rgba(244, 246, 251, 0.96);
		border-radius: 12px;
		z-index: 6;
		text-align: center;
		padding: 20px;
		.mdi { font-size: 34px; color: var(--font_placeholder); }
		p { margin: 0; font-size: 15px; font-weight: 700; color: var(--font_des); }
		small { font-size: 13px; color: var(--font_sub); }
	}
	.rp-label {
		color: #18364b;
		background: rgba(255, 255, 255, 0.92);
		border: 1px solid rgba(30, 27, 75, 0.18);
		border-radius: 8px;
		padding: 3px 8px;
		font-size: 13px;
		line-height: 1.3;
		text-align: center;
		box-shadow: 0 2px 8px rgba(0, 0, 0, 0.15);
		pointer-events: none;
		white-space: nowrap;
		b { font-size: 13px; }
	}
}
.visual-dashboard .region-polygon-map {
	.rp-error { background: rgba(6, 26, 44, .97); }
	.rp-label { background: #152536; border-color: #57cfff66; color: #eaf6ff; }
	@media (max-width: 767px) { .rpmap { height: 100% !important; min-height: 320px; } }
}
.population-page { .dark-map-controls, .dark-map-tip { top: 72px; } }
@media (max-width: 600px) {
	.population-page .region-polygon-map .rp-mode { top: 68px; }
	.population-page .dark-map-tip { top: 114px; }
}
</style>
