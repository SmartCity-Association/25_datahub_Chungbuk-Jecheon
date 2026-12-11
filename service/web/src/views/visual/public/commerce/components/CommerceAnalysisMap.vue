<template>
  <div class="region-polygon-map commerce-analysis-map">
    <div class="commerce-map-toolbar">
      <div
        class="commerce-map-mode"
        role="group"
        aria-label="지도 배경 선택"
      >
        <button
          type="button"
          :aria-pressed="!baseMap"
          @click="setMapMode(false)"
        >
          분석 지도
        </button>
        <button
          type="button"
          :aria-pressed="baseMap"
          @click="setMapMode(true)"
        >
          일반 지도
        </button>
      </div>
    </div>
    <div class="commerce-map-stage">
      <settlement-kakao-map
        v-if="baseMap"
        ref="kakaoMap"
        :features="features"
        code-property="adm_cd"
        :polygon-styles="styleByCode"
        :polygon-tips="tipByCode"
        :overlays="overlays"
        :selected-code="selectedCode"
        :markers="markers"
        :stable-clusters="true"
        :synchronized-view="true"
        :viewport="viewport"
        :show-legend="false"
        @select="$emit('select', $event)"
      />
      <dark-boundary-map
        v-else
        ref="boundaryMap"
        :features="features"
        :style-by-code="styleByCode"
        :tip-by-code="tipByCode"
        :overlays="overlays"
        :selected-code="selectedCode"
        :markers="markers"
        :cluster-markers="true"
        :compact-markers="true"
        :stable-clusters="true"
        :synchronized-view="true"
        :viewport="viewport"
        :max-zoom="512"
        height="100%"
        @select="$emit('select', $event)"
      />
      <div class="rp-slot">
        <slot />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, shallowRef, watch } from 'vue'
import DarkBoundaryMap from '@/components/map/DarkBoundaryMap.vue'
import SettlementKakaoMap from '../../settlement/components/SettlementKakaoMap.vue'

const props = defineProps({
	features: { type: Array, default: () => [] },
	styleByCode: { type: Object, default: () => ({}) },
	tipByCode: { type: Object, default: () => ({}) },
	overlays: { type: Array, default: () => [] },
	markers: { type: Array, default: () => [] },
	selectedCode: { type: String, default: null },
})
defineEmits(['select'])
const baseMap = ref(false)
const boundaryMap = ref(null), kakaoMap = ref(null), viewport = shallowRef(null)
function setMapMode(base) {
	if (base === baseMap.value) return
	viewport.value = (baseMap.value ? kakaoMap.value : boundaryMap.value)?.getViewport() || null
	baseMap.value = base
}
watch(() => props.features, () => { viewport.value = null })
</script>

<style lang="scss">
.commerce-analysis-map {
	position: relative; display: flex; flex-direction: column; gap: 10px; width: 100%; min-width: 0; overflow: hidden;
	.commerce-map-toolbar { display: flex; justify-content: flex-end; flex-shrink: 0; }
	.commerce-map-stage { position: relative; flex: 1; min-height: 0; min-width: 0; overflow: hidden; border-radius: 10px; }
	.commerce-map-stage > .dark-boundary-map { min-height: 0; }
	.settlement-kakao-map, .settlement-kakao-map .skmap { height: 100%; min-height: 0; }
	.map-distance-scale { left: auto; right: 14px; bottom: 44px; }
	.commerce-map-mode { display: flex; flex-wrap: wrap; overflow: hidden; background: var(--dash-selected); border: 1px solid var(--dash-control-line); border-radius: 7px; }
	.commerce-map-mode button { border: 0; background: transparent; color: var(--dash-muted); font-size: 13px; padding: 6px 10px; cursor: pointer; }
	.commerce-map-mode button[aria-pressed='true'] { background: var(--dash-blue); color: #fff; }
	.commerce-map-mode button:focus-visible { outline: 2px solid var(--dash-cyan); outline-offset: -3px; }
	.rp-slot > * { position: absolute; z-index: 5; }
	.commerce-facility-marker { display: grid; place-items: center; width: 22px; height: 22px; border-radius: 50%; background: var(--dash-panel-alt); border: 1px solid currentColor; font-size: 14px; }
	.rp-label { padding: 3px 7px; border: 1px solid var(--dash-control-line); border-radius: 5px; color: #fff; background: var(--dash-selected); font-size: 13px; text-align: center; pointer-events: none; }
}
</style>
