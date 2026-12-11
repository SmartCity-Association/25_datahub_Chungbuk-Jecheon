<template>
  <div class="settlement-kakao-map">
    <div
      ref="mapEl"
      class="skmap"
    />
    <map-hover-tooltip v-if="hoverTip" :details="hoverTip" />
    <div
      class="map-distance-scale"
      role="status"
      :aria-label="`지도 축척 ${distanceScale.label}`"
    >
      <span>{{ distanceScale.label }}</span><i :style="{ width: `${distanceScale.width}px` }" />
    </div>
    <facility-canvas-layer
      v-if="canvasPoints.length"
      :points="canvasPoints"
      :width="canvasWidth"
      :height="canvasHeight"
    />
    <div
      v-if="errorMessage"
      class="kakao-error"
      role="alert"
    >
      {{ errorMessage }}
    </div>

    <!-- 히트맵 범례 -->
    <div
      v-if="showHeatmap && showLegend"
      class="map-legend"
    >
      <div class="lg-title">
        {{ reference ? '사용자 참고 지수' : '정주환경 종합지수' }}
      </div>
      <div
        v-for="band in bands"
        :key="band.label"
        class="lg-item"
      >
        <span
          class="lg-swatch"
          :style="{ background: band.color }"
        />
        <span class="lg-label">{{ band.label }}</span>
      </div>
    </div>

    <section
      v-if="clusterDetails"
      class="cluster-detail"
      aria-label="선택한 시설 묶음"
      @keydown.esc.stop="closeClusterDetails"
    >
      <div class="cluster-detail-head">
        <strong>{{ clusterDetails.categoryLabel }} {{ clusterDetails.members.length.toLocaleString() }}개</strong>
        <button
          type="button"
          aria-label="시설 목록 닫기"
          @click="closeClusterDetails"
        >
          ×
        </button>
      </div>
      <ul class="cluster-detail-list">
        <li
          v-for="facility in clusterPageItems"
          :key="facility.id"
        >
          <strong>{{ facility.name }}</strong>
          <span>{{ facility.kind }}</span>
          <p v-if="facility.address">
            {{ facility.address }}
          </p>
        </li>
      </ul>
      <div class="cluster-detail-pages">
        <button
          type="button"
          :disabled="clusterPage === 0"
          @click="clusterPage--"
        >
          이전
        </button>
        <span aria-live="polite">{{ clusterPage + 1 }} / {{ clusterPageCount }}</span>
        <button
          type="button"
          :disabled="clusterPage + 1 >= clusterPageCount"
          @click="clusterPage++"
        >
          다음
        </button>
      </div>
    </section>
  </div>
</template>

<script>
import { region } from '@/utils/region.mjs'
import { markRaw } from 'vue'
import FacilityCanvasLayer from '@/components/map/FacilityCanvasLayer.vue'
import MapHoverTooltip from '@/components/map/MapHoverTooltip.vue'
import { formatFullName } from '@/utils/settlement'
import { SETTLEMENT_SCORE_BANDS as SOURCE_SCORE_BANDS } from '@/utils/settlementDatamart.mjs'
import { loadKakaoSdk } from '@/utils/kakaoLoader'
import { clusterMapPoints, markerRegionKey, cachedGeographicClusterLayout, mapResolutionLevel, mapLevelResolution, mapDistanceScale, visibleMapPoint } from '@/utils/mapMarkerClusters'
import { formatDisplayNumber } from '@/utils/displayNumber.mjs'

const SCORE_BANDS = SOURCE_SCORE_BANDS
const scoreToColor = score => score == null ? '#263b4b' : SCORE_BANDS.find(band => score >= band.min)?.color || '#263b4b'
// Kakao SDK 4.5.26 scale table: level 8 = 2km, level 7 = 1km.
const INDIVIDUAL_LEVEL = 7

export default {
	name: 'SettlementKakaoMap',
	components: { FacilityCanvasLayer, MapHoverTooltip },
	props: {
		features: { type: Array, default: () => [] },
		markers: { type: Array, default: () => [] },
		maxMarkerLevel: { type: Number, default: Infinity },
		stableClusters: { type: Boolean, default: false },
		synchronizedView: { type: Boolean, default: false },
		viewport: { type: Object, default: null },
		scoreByCode: { type: Object, default: () => ({}) },
		selectedCode: { type: String, default: null },
		showHeatmap: { type: Boolean, default: true },
		showLegend: { type: Boolean, default: true },
		codeProperty: { type: String, default: 'adm_cd2' },
		polygonStyles: { type: Object, default: () => ({}) },
		polygonTips: { type: Object, default: () => ({}) },
		overlays: { type: Array, default: () => [] },
		reference: Boolean,
	},
	emits: ['select', 'marker-visibility', 'view-change'],
	// Kakao 객체는 Vue 반응형 프록시로 감싸면 SDK가 오동작하므로 data()에 두지 않고
	// 인스턴스 프로퍼티(this.map 등)로 관리한다. 반응형이 필요한 값만 data()에 둔다.
	data() {
		return {
			clusteredMode: true,
			overviewMode: false,
			canvasPoints: markRaw([]),
			canvasWidth: 0,
			canvasHeight: 0,
			clusterDetails: null,
			clusterPage: 0,
			bands: SCORE_BANDS,
			ready: false,
			errorMessage: '',
			hoverTip: null,
			distanceScale: mapDistanceScale(mapLevelResolution(8)),
		}
	},
	computed: {
		clusterPageCount() { return Math.ceil((this.clusterDetails?.members.length || 0) / 25) },
		clusterPageItems() { return this.clusterDetails?.members.slice(this.clusterPage * 25, (this.clusterPage + 1) * 25) || [] },
	},
	watch: {
		viewport(view) { if (this.ready && view) this.restoreViewport(view) },
		features() { this.clearCanvasPoints(); this.closeClusterDetails(); if (this.ready) this.drawFeatures() },
		markers() { this.clearCanvasPoints(); this.closeClusterDetails(); if (this.ready) this.queueMarkerRefresh() },
		scoreByCode: { deep: true, handler() { if (this.ready) this.restyle() } },
		polygonStyles() { if (this.ready) this.restyle() },
		overlays() { if (this.ready) this.drawLabels() },
		showHeatmap() { if (this.ready) this.restyle() },
		selectedCode(code) {
			this.clearCanvasPoints()
			this.closeClusterDetails()
			if (!this.ready) return
			this.restyle()
			if (code) this.panToDong(code)
			this.queueMarkerRefresh()
		},
	},
	created() {
		this.map = null
		this.polyItems = []      // { code, polygon }
		this.labelOverlays = []
		this.markerOverlays = new Map()
		this._markerRecords = []
		this._visibleMarkerPoints = []
		this._lastMarkerSource = null
		this._lastMarkerLevel = null
		this._geographicGroups = null
		this._geographicSource = null
		this._geographicLevel = null
		this._alive = true
		this._idleHandler = null
		this._movementHandler = null
		this._mapMoving = false
		this._resizeObserver = null
		this._markerRefreshTimer = null
	},
	async mounted() {
		try {
			await this.loadSdk()
			if (!this._alive) return // SDK 로드 중 언마운트되면 죽은 인스턴스에서 초기화 방지
			this.initMap()
			this.ready = true
			this.drawFeatures()
			if (this.viewport) this.restoreViewport(this.viewport)
			else if (this.selectedCode) this.panToDong(this.selectedCode)
			this._resizeObserver = new ResizeObserver(() => this.resizeMap())
			this._resizeObserver.observe(this.$refs.mapEl)
		} catch (e) {
			console.error('[SettlementMap] 초기화 실패:', e)
			if (this._alive) this.errorMessage = '일반 지도를 불러오지 못했습니다. 분석 지도를 이용해주세요.'
		}
	},
	beforeUnmount() {
		this._alive = false
		this._resizeObserver?.disconnect()
		clearTimeout(this._markerRefreshTimer)
		if (this.map && this._idleHandler) {
			kakao.maps.event.removeListener(this.map, 'idle', this._idleHandler)
			for (const name of ['bounds_changed', 'dragstart', 'zoom_start']) {
				kakao.maps.event.removeListener(this.map, name, this._movementHandler)
			}
		}
		this.hoverTip = null
		this.clearPolygons()
		this.clearLabels()
		this.clearMarkers()
	},
	methods: {
		loadSdk() {
			return loadKakaoSdk()
		},
		initMap() {
			/* global kakao */
			const el = this.$refs.mapEl
			this.map = new kakao.maps.Map(el, {
				center: new kakao.maps.LatLng(...region.defaultCenter),
				level: 8,
			})
			this.map.addControl(new kakao.maps.MapTypeControl(), kakao.maps.ControlPosition.TOPRIGHT)
			this.map.addControl(new kakao.maps.ZoomControl(), kakao.maps.ControlPosition.RIGHT)
			this._movementHandler = () => {
				this.hoverTip = null
				this._mapMoving = true
				clearTimeout(this._markerRefreshTimer)
				this.clearCanvasPoints()
				this.closeClusterDetails()
			}
			this._idleHandler = () => { this._mapMoving = false; this.updateViewport(); this.queueMarkerRefresh() }
			kakao.maps.event.addListener(this.map, 'idle', this._idleHandler)
			for (const name of ['bounds_changed', 'dragstart', 'zoom_start']) {
				kakao.maps.event.addListener(this.map, name, this._movementHandler)
			}
		},
		getViewport() {
			if (!this.map) return null
			const center = this.map.getCenter(), level = this.map.getLevel()
			return { lat: center.getLat(), lng: center.getLng(), level, metersPerPixel: mapLevelResolution(level) }
		},
		restoreViewport(view) {
			if (!this.map || !view || ![view.lat, view.lng, view.metersPerPixel].every(Number.isFinite) || view.metersPerPixel <= 0) return
			const level = Number.isFinite(view.level) ? view.level : mapResolutionLevel(view.metersPerPixel)
			this.map.setLevel(Math.max(1, Math.min(14, level)))
			this.map.setCenter(new kakao.maps.LatLng(view.lat, view.lng))
			this._mapMoving = false
			this.updateViewport()
			this.queueMarkerRefresh()
		},
		updateViewport() {
			const view = this.getViewport()
			if (!view) return
			// Measure the local projected distance for the scale bar. Shared view
			// state uses the SDK's discrete level, avoiding round-trip zoom drift.
			const projection = this.map.getProjection()
			const a = projection.containerPointFromCoords(new kakao.maps.LatLng(view.lat, view.lng))
			const b = projection.containerPointFromCoords(new kakao.maps.LatLng(view.lat, view.lng + .01))
			const pixels = Math.hypot(b.x - a.x, b.y - a.y)
			const resolution = pixels > 0 ? 6371008.8 * Math.cos(view.lat * Math.PI / 180) * .01 * Math.PI / 180 / pixels : view.metersPerPixel
			this.distanceScale = mapDistanceScale(resolution)
			if (this.synchronizedView) this.$emit('view-change', view)
		},
		// ---- geometry helpers ----
		toLatLng(coord) {
			return new kakao.maps.LatLng(Number(coord[1]), Number(coord[0]))
		},
		geometryPaths(geometry) {
			if (!geometry) return []
			if (geometry.type === 'Polygon') {
				return [geometry.coordinates.map(ring => ring.map(this.toLatLng))]
			}
			if (geometry.type === 'MultiPolygon') {
				return geometry.coordinates.map(poly => poly.map(ring => ring.map(this.toLatLng)))
			}
			return []
		},
		centroid(feature) {
			// 가장 큰 폴리곤의 외곽 링 평균
			const geom = feature.geometry
			let ring = null
			if (geom.type === 'Polygon') ring = geom.coordinates[0]
			else if (geom.type === 'MultiPolygon') {
				ring = geom.coordinates.reduce((best, poly) =>
					(!best || poly[0].length > best.length) ? poly[0] : best, null)
			}
			if (!ring || !ring.length) return null
			let x = 0, y = 0
			ring.forEach(c => { x += c[0]; y += c[1] })
			return { lng: x / ring.length, lat: y / ring.length }
		},
		// ---- styling ----
		styleFor(code, hover = false) {
			const selected = this.selectedCode
			const style = this.polygonStyles?.[code]
			if (style) return { ...style,
				strokeWeight: selected === code ? 4.5 : hover ? 3 : (style.strokeWeight ?? 1.4),
				strokeColor: selected === code || hover ? '#38c4f0' : style.strokeColor,
				fillOpacity: selected === code ? .85 : hover ? .75 : (style.fillOpacity ?? .6),
				zIndex: selected === code ? 60 : hover ? 20 : 3 }
			if (!this.showHeatmap) {
				const base = {
					strokeWeight: 1.5, strokeColor: '#1688a6', strokeOpacity: 0.85,
					fillColor: '#175a74', fillOpacity: hover ? 0.22 : 0.08, zIndex: 2,
				}
				if (selected === code) return { ...base, strokeWeight: 4, strokeColor: '#21d4fd', fillOpacity: 0.35, zIndex: 50 }
				return base
			}
			const color = scoreToColor(this.scoreByCode[code])
			if (selected && selected === code) {
				return { strokeWeight: 4.5, strokeColor: '#21d4fd', strokeOpacity: 1, fillColor: color, fillOpacity: 0.85, zIndex: 60 }
			}
			if (selected && selected !== code) {
				return { strokeWeight: 1, strokeColor: '#9aa0ab', strokeOpacity: 0.45, fillColor: '#5b5b66', fillOpacity: 0.28, zIndex: 1 }
			}
			return {
				strokeWeight: hover ? 3 : 1.4,
				strokeColor: hover ? '#21d4fd' : '#175a74',
				strokeOpacity: hover ? 1 : 0.65,
				fillColor: color,
				fillOpacity: hover ? 0.75 : 0.55,
				zIndex: hover ? 20 : 3,
			}
		},
		// ---- drawing ----
		clearPolygons() {
			this.polyItems.forEach(it => it.polygon.setMap(null))
			this.polyItems = []
		},
		drawFeatures() {
			this.clearPolygons()
			this.hoverTip = null
			const map = this.map
			this.features.forEach(feature => {
				const code = feature.properties?.[this.codeProperty || 'adm_cd2'] || feature.properties?.adm_cd
				this.geometryPaths(feature.geometry).forEach(path => {
					const polygon = new kakao.maps.Polygon({ map, path, ...this.styleFor(code) })
					const item = { code, polygon }
					this.polyItems.push(item)

					kakao.maps.event.addListener(polygon, 'mouseover', event => {
						polygon.setOptions(this.styleFor(code, true))
						this.showInfo(feature, code, event)
					})
					kakao.maps.event.addListener(polygon, 'mousemove', event => this.showInfo(feature, code, event))
					kakao.maps.event.addListener(polygon, 'mouseout', () => {
						polygon.setOptions(this.styleFor(code, false))
						this.hoverTip = null
					})
					kakao.maps.event.addListener(polygon, 'click', () => {
						this.$emit('select', code)
					})
				})
			})
			this.fitBounds()
			this.drawLabels()
			this.queueMarkerRefresh()
		},
		clearLabels() {
			this.labelOverlays?.forEach(overlay => overlay.setMap(null))
			this.labelOverlays = []
		},
		drawLabels() {
			this.clearLabels()
			for (const item of this.overlays || []) {
				const content = document.createElement('div')
				content.className = 'rp-label'
				content.innerHTML = item.html
				this.labelOverlays.push(new kakao.maps.CustomOverlay({ map: this.map,
					position: new kakao.maps.LatLng(item.lat, item.lng), content, yAnchor: .5, zIndex: 40 }))
			}
		},
		restyle() {
			this.hoverTip = null
			this.polyItems.forEach(it => it.polygon.setOptions(this.styleFor(it.code, false)))
		},
		showInfo(feature, code, event) {
			const name = String(formatFullName(feature.properties?.adm_nm) || '').replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character]))
			const score = this.scoreByCode[code]
			const scoreHtml = this.showHeatmap && score != null
				? `${this.reference ? '참고 지수' : '종합지수'} ${formatDisplayNumber(score)}` : '지수 산출 불가·미제공'
			const html = this.polygonTips?.[code] || `<strong>${name}</strong><br>${scoreHtml}`
			const center = event?.latLng ? null : this.centroid(feature)
			const position = event?.latLng || (center && new kakao.maps.LatLng(center.lat, center.lng))
			if (!position) return
			const point = this.map.getProjection().containerPointFromCoords(position)
			const { clientWidth: width, clientHeight: height } = this.$refs.mapEl
			this.hoverTip = { html, x: point.x, y: point.y, width, height }
		},
		// Polygon.getPath() 는 홀(hole)이 있으면 중첩 배열을 반환하므로 재귀로 순회
		extendBounds(bounds, polygon) {
			const walk = (node) => {
				if (!node) return
				if (node instanceof kakao.maps.LatLng) bounds.extend(node)
				else if (Array.isArray(node)) node.forEach(walk)
			}
			walk(polygon.getPath())
		},
		fitBounds() {
			if (!this.polyItems.length) return
			const bounds = new kakao.maps.LatLngBounds()
			this.polyItems.forEach(it => this.extendBounds(bounds, it.polygon))
			if (!bounds.isEmpty()) this.map.setBounds(bounds, 20, 20, 20, 20)
		},
		panToDong(code) {
			const items = this.polyItems.filter(it => it.code === code)
			if (!items.length) return
			const bounds = new kakao.maps.LatLngBounds()
			items.forEach(it => this.extendBounds(bounds, it.polygon))
			if (!bounds.isEmpty()) this.map.setBounds(bounds, 60, 60, 60, 60)
		},
		// 실제 시설 목록은 부모에서 범위/행정동/카테고리 필터를 적용해 전달한다.
		zoomToFacilities() {
			if (!this._alive || !this.map || this.map.getLevel() <= INDIVIDUAL_LEVEL) return
			this.map.setLevel(INDIVIDUAL_LEVEL)
			this.queueMarkerRefresh()
		},
		zoomToClusters() {
			if (!this._alive || !this.map) return
			if (this.map.getLevel() > INDIVIDUAL_LEVEL && this.map.getLevel() <= this.maxMarkerLevel) return
			// Level 8 is the same 2km grouped scale used by the analysis map.
			if (this.map.getLevel() !== INDIVIDUAL_LEVEL + 1) this.map.setLevel(INDIVIDUAL_LEVEL + 1)
			this.queueMarkerRefresh()
		},
		resizeMap() {
			if (!this._alive || !this.map) return
			this.hoverTip = null
			const center = this.map.getCenter(), level = this.map.getLevel()
			this.clearCanvasPoints()
			this.map.relayout()
			this.map.setCenter(center)
			if (this.map.getLevel() !== level) this.map.setLevel(level)
			// relayout need not dispatch idle. Rebuild screen coordinates even when
			// a prior bounds_changed event temporarily marked the map as moving.
			this._mapMoving = false
			this.updateViewport()
			this.queueMarkerRefresh()
		},
		emitMarkerVisibility(mode, visibleCount = 0, markerCount = 0) {
			this.$emit('marker-visibility', { mode, totalCount: this.markers.length, visibleCount, markerCount })
		},
		queueMarkerRefresh() {
			if (!this._alive || !this.ready) return
			clearTimeout(this._markerRefreshTimer)
			this._markerRefreshTimer = setTimeout(() => this.refreshMarkers(), 100)
		},
		clearMarkers() {
			this.closeClusterDetails()
			this._visibleMarkerPoints = []
			this.clearCanvasPoints()
			this.clearMarkerOverlays()
		},
		clearCanvasPoints() { if (this.canvasPoints.length) this.canvasPoints = markRaw([]) },
		clearMarkerOverlays() {
			this.markerOverlays.forEach(item => this.removeMarkerOverlay(item))
			this.markerOverlays.clear()
		},
		removeMarkerOverlay(item) {
			if (item.clickHandler) item.element.removeEventListener('click', item.clickHandler)
			if (item.pointerHandler) item.element.removeEventListener('pointerdown', item.pointerHandler)
			item.overlay.setMap(null)
		},
		zoomToCluster(record) {
			if (!this._alive || !this.map) return
			if (this.map.getLevel() <= 1) {
				const members = (record.geographic ? record.members : this._visibleMarkerPoints.filter(point => record.cluster
					? point.category === record.category && (!record.regionBy || markerRegionKey(point, record.regionBy) === record.regionKey) && point.x >= record.minX && point.x <= record.maxX && point.y >= record.minY && point.y <= record.maxY
					: point.id === record.id))
					.map(({ id, name, kind, address }) => ({ id, name, kind, address }))
				this.clusterPage = 0
				this.clusterDetails = members.length ? { members, categoryLabel: record.categoryLabel } : null
				return
			}
			this.closeClusterDetails()
			this.map.setCenter(new kakao.maps.LatLng(record.lat, record.lng))
			this.map.setLevel(Math.max(1, this.map.getLevel() - 1))
		},
		closeClusterDetails() { this.clusterDetails = null; this.clusterPage = 0 },
		placeClusterBubbles(records, width, height) {
			// Region/category groups can exceed the density target. Index nearby
			// bubbles so placement does not scan every region for each candidate.
			const occupied = new Map(), bucketSize = 64
			const occupy = point => {
				const key = `${Math.floor(point.x / bucketSize)}:${Math.floor(point.y / bucketSize)}`
				if (!occupied.has(key)) occupied.set(key, [])
				occupied.get(key).push(point)
			}
			records.filter(record => !record.grouped).forEach(record => occupy({ x: record.x, y: record.y - 4, radius: 12 }))
			return records.map(record => {
				if (!record.grouped) return record
				const radius = record.count >= 100 ? 18 : 16
				const inset = radius + 3
				const clampX = x => Math.max(inset, Math.min(width - inset, x))
				const clampY = y => Math.max(inset, Math.min(height - inset, y))
				let displayX = clampX(record.x), displayY = clampY(record.y)
				const fits = (x, y) => {
					const reach = radius + 18 + 5
					for (let col = Math.floor((x - reach) / bucketSize); col <= Math.floor((x + reach) / bucketSize); col++) {
						for (let row = Math.floor((y - reach) / bucketSize); row <= Math.floor((y + reach) / bucketSize); row++) {
							for (const point of occupied.get(`${col}:${row}`) || []) {
								if ((point.x - x) ** 2 + (point.y - y) ** 2 < (radius + point.radius + 5) ** 2) return false
							}
						}
					}
					return true
				}
				if (!fits(displayX, displayY)) {
					let nearest = Infinity
					// Search only a local neighbourhood; retain the true center for clicks.
					for (let y = Math.max(inset, record.y - 96); y <= Math.min(height - inset, record.y + 96); y += 8) {
						for (let x = Math.max(inset, record.x - 96); x <= Math.min(width - inset, record.x + 96); x += 8) {
							const distance = (record.x - x) ** 2 + (record.y - y) ** 2
							if (distance > 96 ** 2 || distance >= nearest || !fits(x, y)) continue
							nearest = distance; displayX = x; displayY = y
						}
					}
				}
				occupy({ x: displayX, y: displayY, radius })
				// Only the button moves; geographic center and member bounds stay exact.
				return { ...record, displayX, displayY }
			})
		},
		updateMarkerContent(item, record, level) {
			item.iconElement.className = `mdi ${record.icon}`
			if (record.grouped) {
				const title = `${record.categoryLabel} ${record.count.toLocaleString()}개 · ${level <= 1 ? '시설 목록 보기' : '눌러서 확대'}`
				item.countElement.textContent = record.count.toLocaleString()
				item.element.title = title
				item.element.setAttribute('aria-label', title)
				item.element.setAttribute('data-cluster-id', record.id)
				if (record.geographic) {
					item.element.setAttribute('data-display-lat', record.displayLat)
					item.element.setAttribute('data-display-lng', record.displayLng)
				}
				item.element.style.setProperty('--cluster-color', record.color)
				item.element.className = `sk-poi-cluster${record.count >= 100 ? ' is-large' : ''}`
				item.element.style.transform = `translate(${record.displayX - record.x}px, ${record.displayY - record.y}px)`
			} else {
				item.element.title = record.title
				item.element.style.background = record.color
			}
			item.record = record
		},
		refreshMarkers() {
			if (!this._alive || !this.ready || !this.map || this._mapMoving) return
			this.closeClusterDetails()
			const level = this.map.getLevel()
			this._lastMarkerLevel = level
			this.overviewMode = level > this.maxMarkerLevel
			if (this.overviewMode) { this.clearMarkers(); this.emitMarkerVisibility('overview'); return }
			const mode = level <= INDIVIDUAL_LEVEL ? 'individual' : 'cluster'
			this.clusteredMode = level > INDIVIDUAL_LEVEL
			const { clientWidth: width, clientHeight: height } = this.$refs.mapEl
			if (!width || !height) { this.clearMarkers(); this.emitMarkerVisibility(mode); return }

			// 경위도 객체는 입력 목록이 바뀔 때만 만들고, 이동 중에는 화면 범위만 비교한다.
			if (this._lastMarkerSource !== this.markers) {
				this._lastMarkerSource = this.markers
				this._markerRecords = this.markers.flatMap(marker => {
					if (marker.lat == null || marker.lng == null || marker.lat === '' || marker.lng === '') return []
					const lat = Number(marker.lat), lng = Number(marker.lng)
					if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) return []
					const id = String(marker.id ?? `${marker.category}:${lat}:${lng}:${marker.name}`)
					const name = String(marker.name || '시설')
					const kind = String(marker.kind || marker.category || '')
					const category = String(marker.category || 'facility')
					const categoryLabel = String(marker.categoryLabel || marker.kind || '시설')
					const address = String(marker.address || '')
					const title = [name, kind, address].filter(Boolean).join(' · ')
					const icon = /^mdi-[a-z0-9-]+$/.test(marker.icon || '') ? marker.icon : 'mdi-map-marker'
					const color = /^#[0-9a-f]{6}$/i.test(marker.color || '') ? marker.color : '#21d4fd'
					return [{ id, lat, lng, name, kind, category, categoryLabel, address, title, icon, color,
						admCode: marker.admCode, dongCode: marker.dongCode, sigunCode: marker.sigunCode,
						position: new kakao.maps.LatLng(lat, lng) }]
				})
			}
			const bounds = this.map.getBounds()
			const projection = this.map.getProjection()
			const points = this._markerRecords.filter(record => this.stableClusters || bounds.contain(record.position)).map(record => {
				const point = projection.containerPointFromCoords(record.position)
				return { ...record, x: point.x, y: point.y }
			}).filter(point => !this.stableClusters || visibleMapPoint(point, width, height, 10))
			this._visibleMarkerPoints = points
			if (!this.clusteredMode) {
				this.clearMarkerOverlays()
				this.canvasWidth = width
				this.canvasHeight = height
				this.canvasPoints = markRaw(points)
				this.emitMarkerVisibility(mode, points.length, points.length)
				return
			}
			this.clearCanvasPoints()
			const maxMarkers = Math.min(36, Math.max(12, Math.floor(width * height / 10000)))
			let clusters
			if (this.stableClusters) {
				if (this._geographicSource !== this.markers) {
					this._geographicLayout = cachedGeographicClusterLayout(this.markers)
					this._geographicSource = this.markers
				}
				this._geographicGroups = this._geographicLayout.get(level) || []
				clusters = this._geographicGroups.map(record => {
					const point = projection.containerPointFromCoords(new kakao.maps.LatLng(record.lat, record.lng))
					const display = projection.containerPointFromCoords(new kakao.maps.LatLng(record.displayLat, record.displayLng))
					return { ...record, x: point.x, y: point.y, displayX: display.x, displayY: display.y }
				})
					.filter(point => visibleMapPoint({ x: point.displayX, y: point.displayY }, width, height, 20))
			} else clusters = clusterMapPoints(points, {
				width, height, scale: 1, offsetX: 0, offsetY: 0,
				cellSize: 96, maxMarkers, padding: 20, groupBy: 'category',
				regionBy: level <= INDIVIDUAL_LEVEL + 1 ? 'admCode' : undefined,
			})
			const grouped = clusters.map(record => ({ ...record, grouped: record.cluster || this.clusteredMode }))
			const positioned = this.stableClusters ? grouped : this.placeClusterBubbles(grouped, width, height)
			this.emitMarkerVisibility(mode, clusters.reduce((count, cluster) => count + cluster.count, 0), positioned.length)
			const visible = new Map(positioned.map(record => {
				const grouped = record.cluster || this.clusteredMode
				const key = `${grouped ? 'cluster' : 'poi'}:${record.id}`
				return [key, { ...record, grouped, position: new kakao.maps.LatLng(record.lat, record.lng) }]
			}))
			this.markerOverlays.forEach((item, id) => {
				if (!visible.has(id)) {
					this.removeMarkerOverlay(item)
					this.markerOverlays.delete(id)
				}
			})
			visible.forEach((record, id) => {
				const existing = this.markerOverlays.get(id)
				if (existing) {
					if (existing.record.lat !== record.lat || existing.record.lng !== record.lng) existing.overlay.setPosition(record.position)
					this.updateMarkerContent(existing, record, level)
					return
				}
				const element = document.createElement(record.grouped ? 'button' : 'div')
				element.className = record.grouped ? 'sk-poi-cluster' : 'sk-poi'
				const iconElement = document.createElement('span')
				iconElement.setAttribute('aria-hidden', 'true')
				element.appendChild(iconElement)
				let countElement = null
				if (record.grouped) {
					element.type = 'button'
					countElement = document.createElement('span')
					countElement.className = 'sk-poi-count'
					element.appendChild(countElement)
				}
				const overlay = new kakao.maps.CustomOverlay({
					map: this.map, position: record.position, content: element, yAnchor: 0.5, zIndex: 70, clickable: true,
				})
				const item = { overlay, element, iconElement, countElement, record }
				if (record.grouped) {
					item.clickHandler = event => {
						event.stopPropagation()
						if (this._lastMarkerSource !== this.markers || this._lastMarkerLevel !== this.map.getLevel()) this.refreshMarkers()
						const current = this.markerOverlays.get(id)
						if (current) this.zoomToCluster(current.record)
					}
					item.pointerHandler = event => event.stopPropagation()
					element.addEventListener('click', item.clickHandler)
					element.addEventListener('pointerdown', item.pointerHandler)
				}
				this.updateMarkerContent(item, record, level)
				this.markerOverlays.set(id, item)
			})
		},
	},
}
</script>

<style lang="scss">
.settlement-kakao-map {
	.map-distance-scale { position: absolute; left: 14px; bottom: 30px; z-index: 5; display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 5px 8px; color: #e6f5ff; background: #10283de8; border-radius: 4px; font-size: 12px; line-height: 1.2; pointer-events: none; i { display: block; height: 6px; border: solid currentColor; border-width: 0 2px 2px; } }
	position: relative; width: 100%;
	.skmap { width: 100%; height: 550px; background: var(--dash-panel, #172131); }
	.rp-label { padding: 4px 7px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 5px; color: var(--dash-text, #e7eef6); background: var(--dash-panel-alt, #111a2a); font-size: 13px; line-height: 1.35; text-align: center; white-space: nowrap; pointer-events: none; }
	.kakao-error { position: absolute; inset: 40% 20px auto; z-index: 10; padding: 20px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 12px; color: var(--dash-muted, #9db2c7); background: var(--dash-panel-alt, #111a2a); text-align: center; font-size: 13px; }
	.map-legend { position: absolute; right: 14px; bottom: 14px; z-index: 5; padding: 10px 12px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 10px; background: var(--dash-panel-alt, #111a2a); box-shadow: 0 6px 18px rgba(0,0,0,.3); font-size: 13px; }
	.lg-title { font-weight: 700; color: var(--dash-text, #e7eef6); margin-bottom: 6px; }
	.lg-item { display: flex; align-items: center; gap: 8px; padding: 2px 0; }
	.lg-swatch { width: 16px; height: 12px; border-radius: 3px; }
	.lg-label { color: var(--dash-muted, #9db2c7); }
	.sk-poi { display: flex; align-items: center; justify-content: center; width: 22px; height: 22px; border: 2px solid #9fefff; border-radius: 50%; box-shadow: 0 2px 6px rgba(0,0,0,.4); color: #fff; font-size: 13px; transform: translateY(-4px); }
	.sk-poi .mdi { line-height: 1; }
	.sk-poi-cluster { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0; box-sizing: border-box; width: 32px; height: 32px; padding: 0; border: 2px solid var(--cluster-color, #78e8ff); border-radius: 999px; background: color-mix(in srgb, var(--cluster-color, #78e8ff) 24%, var(--dash-panel-alt, #111a2a)); color: var(--dash-text, #e7eef6); font-size: 13px; font-weight: 750; line-height: 1; box-shadow: 0 2px 5px #0007; cursor: pointer; }
	.sk-poi-cluster.is-large { width: 36px; height: 36px; font-size: 13px; }
	.sk-poi-cluster .mdi { color: var(--cluster-color, #78e8ff); font-size: 13px; line-height: 13px; }
	.sk-poi-count { line-height: 13px; }
	.sk-poi-cluster:hover { background: color-mix(in srgb, var(--cluster-color, #78e8ff) 38%, var(--dash-panel-alt, #111a2a)); }
	.sk-poi-cluster:focus-visible { outline: 2px solid #fff; outline-offset: 3px; }
	.cluster-detail { position: absolute; z-index: 100; top: 14px; right: 14px; display: flex; flex-direction: column; width: min(340px, calc(100% - 28px)); max-height: calc(100% - 28px); margin: 0; padding: 0; border: 1px solid var(--dash-cyan, #71c8f4); border-radius: 12px; background: var(--dash-panel-alt, #111a2a); box-shadow: 0 8px 30px #0008; color: var(--dash-text, #e7eef6); }
	.cluster-detail-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--dash-control-line, #415e84); font-size: 13px; }
	.cluster-detail-head button { width: 28px; height: 28px; border: 0; border-radius: 6px; background: var(--dash-selected, #1b2942); color: var(--dash-text, #e7eef6); font-size: 20px; }
	.cluster-detail-list { min-height: 0; overflow: auto; margin: 0; padding: 0 12px; list-style: none; }
	.cluster-detail-list li { padding: 10px 0; border-bottom: 1px solid var(--dash-line, #283952); font-size: 13px; }
	.cluster-detail-list strong { display: block; color: var(--dash-text, #e7eef6); font-size: 13px; overflow-wrap: anywhere; }
	.cluster-detail-list span, .cluster-detail-list p { color: var(--dash-muted, #9db2c7); margin: 4px 0 0; overflow-wrap: anywhere; }
	.cluster-detail-pages { display: flex; align-items: center; justify-content: space-between; padding: 8px 12px; border-top: 1px solid var(--dash-control-line, #415e84); font-size: 13px; }
	.cluster-detail-pages button { border: 1px solid var(--dash-control-line, #415e84); border-radius: 5px; background: var(--dash-selected, #1b2942); color: var(--dash-text, #e7eef6); padding: 5px 9px; }
	.cluster-detail-pages button:disabled { opacity: .45; cursor: default; }
}
@media (max-width: 767px) { .settlement-kakao-map .skmap { height: 470px; } }
</style>
