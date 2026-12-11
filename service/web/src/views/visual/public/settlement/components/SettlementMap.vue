<template>
  <div
    class="settlement-map"
    :class="{ 'is-province': province }"
  >
    <div
      class="map-mode"
      aria-label="지도 보기 방식"
    >
      <button
        type="button"
        class="facility-visibility-toggle"
        :class="{ active: showFacilities }"
        :aria-pressed="showFacilities"
        @click="showFacilities = !showFacilities"
      >
        <span
          class="mdi mdi-map-marker-multiple-outline"
          aria-hidden="true"
        />
        시설 {{ showFacilities ? '자동 표시' : '숨김' }}
      </button>
      <button
        type="button"
        :class="{ active: mapMode === 'analysis' }"
        :aria-pressed="mapMode === 'analysis'"
        @click="setMapMode('analysis')"
      >
        분석 지도
      </button>
      <button
        type="button"
        :class="{ active: mapMode === 'base' }"
        :aria-pressed="mapMode === 'base'"
        @click="setMapMode('base')"
      >
        일반 지도
      </button>
    </div>
    <settlement-kakao-map
      v-if="mapMode === 'base'"
      ref="kakaoMap"
      :features="features"
      :score-by-code="scoreByCode"
      :selected-code="selectedCode"
      :show-heatmap="showHeatmap"
      :reference="reference"
      :markers="displayedMarkers"
      :stable-clusters="true"
      :synchronized-view="true"
      :viewport="viewport"
      @select="$emit('select', $event)"
      @marker-visibility="onMarkerVisibility"
    />
    <dark-boundary-map
      v-else
      ref="boundaryMap"
      :features="features"
      code-property="adm_cd2"
      :style-by-code="styleByCode"
      :tip-by-code="tipByCode"
      :selected-code="selectedCode"
      :overlays="labels"
      :markers="displayedMarkers"
      :cluster-markers="true"
      :compact-markers="true"
      :stable-clusters="true"
      :synchronized-view="true"
      :viewport="viewport"
      :max-zoom="512"
      height="var(--settlement-map-height, 560px)"
      @select="$emit('select', $event)"
      @marker-visibility="onMarkerVisibility"
      @reset-view="$emit('reset-view')"
    >
      <div
        v-if="showHeatmap"
        class="analysis-map-legend"
        aria-label="정주환경 지수 범례"
      >
        <span
          v-for="band in bands"
          :key="band.label"
          class="analysis-legend-item"
        >
          <i :style="{ background: band.color }" />{{ band.label }}
        </span>
      </div>
    </dark-boundary-map>
    <div class="map-footer">
      <data-freshness
        v-if="facilityMeta && !facilitiesLoading && !facilityError"
        label="시설 정보"
        :meta="facilityMeta"
      />
      <div
        class="infra-toggles"
        aria-label="지도 인프라 표시"
      >
        <button
          v-for="category in infra"
          :key="category.key"
          type="button"
          :class="{ on: enabledInfra.includes(category.key) }"
          :aria-pressed="enabledInfra.includes(category.key)"
          :style="{ '--infra-color': category.color }"
          @click="toggleInfra(category.key)"
        >
          <span
            class="mdi"
            :class="category.icon"
            aria-hidden="true"
          />{{ category.label }}
        </button>
      </div>
      <p
        v-if="facilityError"
        class="analysis-map-hint facility-error"
        role="alert"
      >
        {{ facilityError }}
        <button
          type="button"
          @click="loadFacilities"
        >
          다시 불러오기
        </button>
      </p>
      <p
        v-else
        class="analysis-map-hint"
        role="status"
      >
        <span
          class="mdi mdi-magnify-plus-outline"
          aria-hidden="true"
        />
        {{ facilityHint }}
        <button
          v-if="showFacilities && !province && facilityMarkers.length"
          type="button"
          class="show-facilities-button"
          :disabled="markerVisibility.mode === 'loading'"
          :aria-label="`${markerVisibility.mode === 'individual' ? '현재 개별 시설 표시' : '현재 시설 집계 표시'} · ${facilityViewAction}`"
          @click="toggleFacilityView"
        >
          {{ facilityViewAction }}
        </button>
      </p>
    </div>
  </div>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { ref, shallowRef, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import api from '@/api'
import DataFreshness from '@/components/visual/DataFreshness.vue'
import DarkBoundaryMap from '@/components/map/DarkBoundaryMap.vue'
import SettlementKakaoMap from './SettlementKakaoMap.vue'
import { formatFullName } from '@/utils/settlement'
import { SETTLEMENT_SCORE_BANDS, settlementScoreColor } from '@/utils/settlementDatamart.mjs'
import { SETTLEMENT_POI_CATEGORIES, indexSettlementPois, selectSettlementPois } from '@/utils/settlementPois'
import { featureCentroid } from '@/utils/boundaries'
import { formatDisplayNumber } from '@/utils/displayNumber.mjs'

const props = defineProps({
	features: { type: Array, default: () => [] },
	facilityFeatures: { type: Array, default: null },
	province: Boolean,
	scoreByCode: { type: Object, default: () => ({}) },
	selectedCode: { type: String, default: null },
	showHeatmap: { type: Boolean, default: true },
	reference: Boolean,
})
defineEmits(['select', 'reset-view'])
const boundaryMap = ref(null)
const kakaoMap = ref(null)
const mapMode = ref('analysis')
const viewport = shallowRef(null)
function setMapMode(mode) {
	if (mode === mapMode.value) return
	const current = mapMode.value === 'base' ? kakaoMap.value : boundaryMap.value
	viewport.value = current?.getViewport() || null
	mapMode.value = mode
}
watch(() => props.features, () => { viewport.value = null })
const showFacilities = ref(true)
const facilityMeta = shallowRef(null)
const markerVisibility = ref({ mode: 'cluster' })
const infra = SETTLEMENT_POI_CATEGORIES
const categoryByKey = Object.fromEntries(infra.map(category => [category.key, category]))
const enabledInfra = ref(infra.map(item => item.key))
const facilitiesByCode = shallowRef(new Map())
const facilitiesLoading = ref(true)
const facilityError = ref('')
let alive = true
let loadSequence = 0
const bands = [...SETTLEMENT_SCORE_BANDS].reverse()
const featureCode = feature => feature.properties?.adm_cd2 || feature.properties?.adm_cd
function safeText(value) { return String(value).replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char])) }

const styleByCode = computed(() => Object.fromEntries(props.features.map(feature => {
	const code = featureCode(feature)
	const dimmed = props.selectedCode && props.selectedCode !== code
	return [code, {
		fillColor: props.showHeatmap ? settlementScoreColor(props.scoreByCode[code]) : '#175a74',
		fillOpacity: dimmed ? 0.25 : 0.88,
		strokeColor: '#071b2c',
		strokeWeight: 1,
	}]
})))

const tipByCode = computed(() => Object.fromEntries(props.features.map(feature => {
	const code = featureCode(feature)
	const score = props.scoreByCode[code]
	const name = safeText(formatFullName(feature.properties?.adm_nm || ''))
	return [code, '<strong>' + name + '</strong><br>' + (score != null ? (props.reference ? '사용자 참고 지수 ' : '정주환경 종합지수 ') + safeText(formatDisplayNumber(score)) : '지수 산출 불가·미제공')]
})))

const labels = computed(() => {
	const visible = [...props.features].sort((a, b) => (props.scoreByCode[featureCode(b)] ?? -Infinity) - (props.scoreByCode[featureCode(a)] ?? -Infinity))
	return visible.map(feature => {
		const point = featureCentroid(feature)
		if (!point) return null
		const code = featureCode(feature)
		const name = safeText((feature.properties?.adm_nm || '').split(' ').pop())
		return { ...point, html: '<span class="settlement-map-label">' + name + (props.showHeatmap ? '<b>' + safeText(formatDisplayNumber(props.scoreByCode[code])) + '</b>' : '') + '</span>' }
	}).filter(Boolean)
})

const facilityMarkers = computed(() => selectSettlementPois(
	facilitiesByCode.value, props.facilityFeatures || props.features, props.selectedCode?.length === 10 ? props.selectedCode : null, enabledInfra.value,
).map(point => {
	const category = categoryByKey[point.category]
	return {
		...point, categoryLabel: category.label, color: category.color, icon: category.icon,
		title: [point.name, point.kind, point.address].filter(Boolean).join(' · '),
		// Only the fixed category palette is inserted as HTML; facility text stays in text bindings.
		html: '<span class="settlement-poi" style="color:' + category.color + '"><span class="mdi ' + category.icon + '" aria-hidden="true"></span></span>',
	}
}))
const displayedMarkers = computed(() => showFacilities.value && !props.province ? facilityMarkers.value : [])
function onMarkerVisibility(state) { markerVisibility.value = state }
const facilityViewAction = computed(() => markerVisibility.value.mode === 'individual' ? '시설 집계 보기' : '개별 시설 보기')
const facilityHint = computed(() => {
	if (facilitiesLoading.value) return '시설 위치를 불러오는 중입니다…'
	if (!showFacilities.value) return '지역 경계와 점수를 보고 있습니다. 시설 표시를 켜면 선택한 종류가 다시 나타납니다.'
	if (props.province) return `${areaProfile.districtLabel}을 선택하면 해당 지역의 생활 시설을 확인할 수 있습니다.`
	if (!facilityMarkers.value.length) return '선택한 지역·분류에 표시할 시설이 없습니다.'
	const count = facilityMarkers.value.length.toLocaleString('ko-KR')
	if (markerVisibility.value.mode === 'overview') return `시설 ${count}곳 · 지도를 확대하면 시설이 표시됩니다`
	if (markerVisibility.value.mode === 'cluster') return `시설 ${count}곳 · 지도를 확대하면 개별 위치를 확인할 수 있습니다`
	return `시설 ${count}곳 · 아이콘을 선택하면 시설 정보를 확인할 수 있습니다`
})

async function loadFacilities() {
	const sequence = ++loadSequence
	facilitiesLoading.value = true
	facilityError.value = ''
	facilityMeta.value = null
	try {
		const data = await api.visualSettlement.getFacilities()
		if (alive && sequence === loadSequence) {
			facilitiesByCode.value = indexSettlementPois(data.points)
			facilityMeta.value = data.meta
		}
	} catch (error) {
		if (alive && sequence === loadSequence) facilityError.value = '시설 위치를 불러오지 못했습니다.'
	} finally {
		if (alive && sequence === loadSequence) facilitiesLoading.value = false
	}
}
onMounted(loadFacilities)
onBeforeUnmount(() => { alive = false })

function toggleInfra(key) {
	showFacilities.value = true
	enabledInfra.value = enabledInfra.value.includes(key)
		? enabledInfra.value.filter(value => value !== key) : [...enabledInfra.value, key]
}
watch(() => props.selectedCode, async code => {
	viewport.value = null
	if (!code) return
	await nextTick()
	boundaryMap.value?.focusFeature(code)
})
watch(mapMode, () => { markerVisibility.value = { mode: 'loading' } })
function fitBounds() {
	if (mapMode.value === 'base') kakaoMap.value?.fitBounds()
	else boundaryMap.value?.fitBounds()
}
function toggleFacilityView() {
	const map = mapMode.value === 'base' ? kakaoMap.value : boundaryMap.value
	if (markerVisibility.value.mode === 'individual') map?.zoomToClusters()
	else map?.zoomToFacilities()
}
defineExpose({ fitBounds })
</script>

<style lang="scss">
.settlement-map {
	min-width: 0; position: relative;
	.map-mode { position: absolute; top: 12px; left: 12px; z-index: 4; display: flex; gap: 6px; }
	.map-mode button { border: 1px solid var(--dash-control-line, #415e84); background: var(--dash-selected, #1b2942); color: var(--dash-muted, #9db2c7); padding: 5px 10px; border-radius: 6px; font-size: 13px; cursor: pointer; }
	.map-mode button.active { background: var(--dash-blue, #5079c9); color: #fff; border-color: var(--dash-control-line, #415e84); }
	.map-mode .facility-visibility-toggle { margin-right: auto; display: inline-flex; align-items: center; gap: 4px; }
	.analysis-map-legend { position: absolute; z-index: 3; right: 12px; bottom: 12px; display: flex; flex-wrap: wrap; gap: 8px; padding: 8px 10px; border: 1px solid var(--dash-line, #283952); border-radius: 8px; background: var(--dash-panel-alt, #111a2a); color: var(--dash-muted, #9db2c7); font-size: 13px; }
	.analysis-legend-item { display: inline-flex; align-items: center; gap: 4px; }
	.analysis-legend-item i { display: inline-block; width: 14px; height: 8px; border-radius: 2px; }
	.map-footer { padding: 10px 16px 12px; }
	.infra-toggles { display: flex; flex-wrap: wrap; gap: 6px; }
	.infra-toggles button { display: inline-flex; align-items: center; gap: 4px; padding: 5px 9px; border: 1px solid var(--dash-line, #283952); border-radius: 999px; background: var(--dash-panel-alt, #111a2a); color: var(--dash-muted, #9db2c7); font-size: 13px; cursor: pointer; }
	.infra-toggles button.on { color: var(--infra-color); border-color: color-mix(in srgb, var(--infra-color) 45%, var(--dash-line, #283952)); background: var(--dash-selected, #1b2942); }
	.analysis-map-hint { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; color: var(--dash-muted, #9db2c7); font-size: 13px; line-height: 1.6; margin: 8px 0 0; }
	.show-facilities-button { margin-left: auto; flex-shrink: 0; color: var(--dash-control-text, #c8ddf2); background: var(--dash-selected, #1b2942); border: 1px solid var(--dash-control-line, #415e84); border-radius: 5px; padding: 3px 8px; font-size: 13px; cursor: pointer; }
	.map-mode button:focus-visible, .infra-toggles button:focus-visible, .show-facilities-button:focus-visible { outline: 2px solid var(--dash-cyan, #71c8f4); outline-offset: 2px; }
	.facility-error { color: #ffb3bd; }
	.facility-error button { color: var(--dash-cyan, #71c8f4); background: transparent; border: 1px solid var(--dash-control-line, #415e84); border-radius: 5px; padding: 4px 8px; }
	.settlement-map-label { display: flex; flex-direction: column; align-items: center; color: var(--dash-text, #e7eef6); font-size: 13px; font-weight: 750; line-height: 1.15; text-shadow: 0 0 4px var(--dash-bg, #0c121e), 0 0 3px var(--dash-bg, #0c121e); }
	.settlement-map-label b { color: var(--dash-cyan, #71c8f4); font-size: 13px; }
	&.is-province .settlement-map-label, &.is-province .settlement-map-label b { font-size: 13px; }
	.settlement-poi { width: 24px; height: 24px; display: grid; place-items: center; background: var(--dash-panel-alt, #111a2a); border: 1px solid currentColor; border-radius: 50%; font-size: 14px; box-shadow: 0 2px 7px rgba(0,0,0,.7); }
}
.settlement-page .settlement-map {
	.dark-map-controls { top: 52px; left: 12px; gap: 6px; }
	.dark-map-label { padding: 0; border: 0; border-radius: 0; background: transparent; box-shadow: none; }
	.dark-map-source { right: 14px; bottom: 50px; }
	.dark-map-tip { top: 52px; }
}
@media (max-width: 600px) { .settlement-map .analysis-map-legend { max-width: calc(100% - 24px); font-size: 13px; gap: 5px; } }
</style>
