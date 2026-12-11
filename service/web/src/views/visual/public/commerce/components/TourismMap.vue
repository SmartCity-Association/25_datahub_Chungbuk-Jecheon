<template>
  <div class="tourism-map">
    <div
      v-show="!useBoundaryMap"
      ref="mapEl"
      class="tmap"
    />
    <dark-boundary-map
      v-if="useBoundaryMap && boundaryFeatures.length"
      class="tourism-boundary-map"
      :features="boundaryFeatures"
      :style-by-code="boundaryStyles"
      :overlays="boundaryLabels"
      :markers="targetMarkers"
      height="100%"
    />
    <div
      v-if="useBoundaryMap && target"
      class="tm-location"
      role="status"
    >
      <span>행정경계 위치 지도</span>
      <strong>{{ target.name }}</strong>
      <small>{{ target.region }} · {{ target.center.lat.toFixed(4) }}° N, {{ target.center.lng.toFixed(4) }}° E</small>
    </div>
    <div
      v-if="boundaryLoading"
      class="tm-loading"
      role="status"
    >
      행정경계 지도를 불러오는 중입니다…
    </div>
    <div
      v-if="errorMsg && !boundaryFeatures.length"
      class="tm-error"
      role="alert"
    >
      <span class="mdi mdi-map-marker-off-outline" />
      <p>{{ errorMsg }}</p>
    </div>
  </div>
</template>

<script>
// 제공 시설 좌표 지도. 시설별 상권·관광지 경계는 제공되지 않습니다.
import { loadKakaoSdk } from '@/utils/kakaoLoader'
import { markRaw } from 'vue'
import { loadBoundaries, sigunName, featureCentroid, dongName } from '@/utils/boundaries'
import DarkBoundaryMap from '@/components/map/DarkBoundaryMap.vue'

function escapeHtml(value) {
	return String(value).replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[character]))
}

export default {
	name: 'TourismMap',
	components: { DarkBoundaryMap },
	props: {
		target: { type: Object, default: null }, // 데이터마트 시설 위치
	},
	data() {
		return { ready: false, errorMsg: '', useBoundaryMap: false, boundaryLoading: false, allBoundaryFeatures: [] }
	},
	computed: {
		boundaryFeatures() {
			const sigun = this.target?.region.split(' ')[0]
			return this.allBoundaryFeatures.filter(feature => sigunName(feature) === sigun)
		},
		boundaryStyles() {
			return Object.fromEntries(this.boundaryFeatures.map(feature => [feature.properties.adm_cd, {
				fillColor: '#17678a', fillOpacity: .65, strokeColor: '#57bbd7', strokeWeight: 1,
			}]))
		},
		boundaryLabels() {
			if (!this.target) return []
			return this.boundaryFeatures.map(feature => {
				const center = featureCentroid(feature)
				return center && { ...center, html: escapeHtml(dongName(feature)) }
			}).filter(Boolean)
		},
		targetMarkers() {
			return this.target ? [{
				...this.target.center, title: this.target.name,
				html: `<span class="tm-target-point"></span><strong class="tm-target-label">${escapeHtml(this.target.name)}</strong>`,
			}] : []
		},
	},
	watch: {
		target() { if (this.ready) this.draw() },
	},
	created() {
		this.map = null
		this.polygon = null
		this.marker = null
		this._alive = true
		this._resizeObserver = null
	},
	async mounted() {
		try {
			await loadKakaoSdk()
			if (!this._alive) return
			/* global kakao */
			this.map = new kakao.maps.Map(this.$refs.mapEl, {
				center: new kakao.maps.LatLng(37.13, 128.21),
				level: 7,
			})
			this.map.addControl(new kakao.maps.ZoomControl(), kakao.maps.ControlPosition.RIGHT)
			this.ready = true
			this.draw()
			if (window.ResizeObserver) {
				this._resizeObserver = new ResizeObserver(() => { if (this.map) this.map.relayout() })
				this._resizeObserver.observe(this.$refs.mapEl)
			}
		} catch (e) {
			if (!this._alive) return
			console.warn('[TourismMap] 행정경계 위치 지도로 전환:', e.message)
			this.ready = false
			this.clear()
			this.useBoundaryMap = true
			this.boundaryLoading = true
			try {
				const boundaries = await loadBoundaries()
				if (!this._alive) return
				this.allBoundaryFeatures = markRaw(boundaries.features)
			} catch (boundaryError) {
				if (this._alive) this.errorMsg = '행정경계 지도를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.'
			} finally {
				if (this._alive) this.boundaryLoading = false
			}
		}
	},
	beforeUnmount() {
		this._alive = false
		if (this._resizeObserver) this._resizeObserver.disconnect()
		this.clear()
	},
	methods: {
		clear() {
			if (this.polygon) { this.polygon.setMap(null); this.polygon = null }
			if (this.marker) { this.marker.setMap(null); this.marker = null }
		},
		draw() {
			this.clear()
			if (!this.target) return
			// The source supplies a point, not a tourism/trade-area boundary.
			this.marker = new kakao.maps.Marker({
				map: this.map,
				position: new kakao.maps.LatLng(this.target.center.lat, this.target.center.lng),
				title: this.target.name,
			})
			this.map.setCenter(new kakao.maps.LatLng(this.target.center.lat, this.target.center.lng))
			this.map.setLevel(5)
		},
	},
}
</script>

<style lang="scss">
.tourism-map {
	position: relative;
	width: 100%;
	.tourism-boundary-map { position: absolute; inset: 0; }
	.tm-location { position: absolute; z-index: 3; top: 14px; right: 14px; display: flex; flex-direction: column; gap: 3px; max-width: calc(100% - 78px); padding: 10px 13px; border: 1px solid var(--dash-control-line); border-radius: 10px; background: var(--dash-panel-alt); pointer-events: none; }
	.tm-location > span { color: var(--dash-cyan); font-size: 13px; }
	.tm-location strong { color: var(--dash-text); font-size: 14px; }
	.tm-location small { color: var(--dash-muted); font-size: 13px; }
	.tm-target-point { display: block; width: 15px; height: 15px; border: 3px solid #dcfcff; border-radius: 50%; background: var(--dash-cyan); box-shadow: 0 0 0 6px color-mix(in srgb, var(--dash-cyan) 19%, transparent), 0 0 24px var(--dash-cyan); }
	.tm-target-label { position: absolute; bottom: 26px; left: 50%; transform: translateX(-50%); padding: 5px 9px; border: 1px solid var(--dash-cyan); border-radius: 7px; background: var(--dash-panel-alt); color: var(--dash-cyan); font-size: 13px; white-space: nowrap; box-shadow: 0 5px 16px #0008; }
	.tm-loading { position: absolute; inset: 45% 10% auto; color: var(--dash-muted); font-size: 13px; text-align: center; }
	.tmap {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		border-radius: 12px;
		background: var(--dash-map);
		// Style road tiles only; markers, controls and vector boundaries retain their colors.
		img[src*="/map_2d"] { filter: invert(.92) hue-rotate(175deg) saturate(.7) brightness(.75); }
	}
	.tm-error {
		position: absolute;
		inset: 0;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 6px;
		background: var(--dash-panel-alt);
		border-radius: 12px;
		z-index: 6;
		.mdi { font-size: 34px; color: var(--font_placeholder); }
		p { margin: 0; font-size: 14px; font-weight: 700; color: var(--font_des); }
	}
}
</style>
