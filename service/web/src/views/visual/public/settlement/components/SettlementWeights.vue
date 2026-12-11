<template>
  <section
    class="settlement-weights sk-card"
    aria-label="정주환경 분석 조건"
  >
    <label
      class="scope-label"
      for="settlement-scope"
    >분석 지역</label>
    <div class="scope-select">
      <select
        id="settlement-scope"
        :value="scope"
        @change="$emit('update:scope', $event.target.value)"
      >
        <option
          v-for="s in scopes"
          :key="s.value"
          :value="s.value"
        >
          {{ s.label }}
        </option>
      </select>
      <span
        class="mdi mdi-chevron-down"
        aria-hidden="true"
      />
    </div>
    <div class="card-hd">
      <div class="hd-left">
        <h3>나만의 선호 조건</h3>
        <button
          type="button"
          class="help-btn"
          :aria-label="tooltip"
        >
          ?
          <span
            class="help-pop"
            role="tooltip"
          >{{ tooltip }}</span>
        </button>
      </div>
      <span class="hd-unit">중요도 0–10</span>
    </div>
    <button
      type="button"
      class="reset-weights"
      @click="$emit('reset')"
    >
      <span class="mdi mdi-restore" /> 테마값으로 초기화
    </button>
    <div class="sliders">
      <div
        v-for="ind in indicators"
        :key="ind.key"
        class="slider-row"
      >
        <div class="slider-top">
          <label
            class="slider-name"
            :for="'weight-' + ind.key"
          >
            <span
              class="mdi"
              :class="ind.icon"
              aria-hidden="true"
            />{{ ind.label }}
          </label>
          <output
            class="slider-val"
            :for="'weight-' + ind.key"
          >{{ weights[ind.key] }}</output>
        </div>
        <input
          :id="'weight-' + ind.key"
          type="range"
          min="0"
          max="10"
          step="0.1"
          :value="weights[ind.key]"
          @input="$emit('update:weight', { key: ind.key, value: Number($event.target.value) })"
          @change="$emit('weight-commit')"
        >
      </div>
    </div>
    <button
      type="button"
      class="btn-reanalyze"
      @click="$emit('reanalyze')"
    >
      <span class="mdi mdi-refresh" /> 분석 지도 다시 보기
    </button>
  </section>
</template>

<script setup>
import { INDICATORS, SCOPES } from '@/utils/settlement'
defineProps({ weights: { type: Object, required: true }, scope: { type: String, default: 'ALL' }, reference: Boolean })
defineEmits(['update:weight', 'update:scope', 'weight-commit', 'reset', 'reanalyze'])
const indicators = INDICATORS
const scopes = SCOPES
const tooltip = '각 항목의 중요도를 0부터 10까지 조정하세요. 값이 클수록 추천에 더 크게 반영됩니다.'
</script>

<style lang="scss">
.settlement-weights {
	display: flex; flex-direction: column; min-height: 0;
	.scope-label { display: block; color: var(--dash-muted, #9db2c7); font-size: 13px; font-weight: 500; margin-bottom: 6px; }
	.scope-select { position: relative; margin-bottom: 16px; }
	.scope-select select { appearance: none; width: 100%; padding: 10px 32px 10px 11px; border-radius: 9px; border: 1px solid var(--dash-control-line, #415e84); background: var(--dash-panel-alt, #111a2a); color: var(--dash-text, #e7eef6); font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; }
	.scope-select > .mdi { position: absolute; right: 10px; top: 8px; color: var(--dash-cyan, #71c8f4); font-size: 18px; pointer-events: none; }
	.hd-sub { color: var(--dash-muted, #9db2c7); font-size: 13px; line-height: 1.5; margin: 0 0 6px; }
	.hd-unit { color: var(--dash-muted, #9db2c7); font-size: 13px; white-space: nowrap; }
	.reset-weights { display: block; margin: 0 0 4px auto; padding: 3px 0; border: 0; background: transparent; color: var(--dash-cyan, #71c8f4); font-size: 13px; cursor: pointer; }
	.sliders { display: flex; flex-direction: column; flex: 1; justify-content: space-between; min-height: 0; gap: 16px; margin-top: 4px; }
	.slider-row { display: flex; flex-direction: column; gap: 6px; }
	.slider-top { display: flex; align-items: center; justify-content: space-between; }
	.slider-name { display: flex; align-items: center; gap: 7px; color: var(--dash-text, #e7eef6); font-size: var(--dash-font-body); font-weight: 500; }
	.slider-name .mdi { color: var(--dash-muted, #9db2c7); font-size: 16px; }
	.slider-val { color: var(--dash-cyan, #71c8f4); font-size: 16px; font-weight: 600; font-variant-numeric: tabular-nums; }
	input[type='range'] { appearance: none; width: 100%; height: 5px; border-radius: 999px; background: var(--dash-line, #283952); cursor: pointer; }
	input[type='range']::-webkit-slider-thumb { appearance: none; width: 14px; height: 14px; border-radius: 50%; background: var(--dash-cyan, #71c8f4); border: 3px solid var(--dash-panel-alt, #111a2a); box-shadow: 0 0 0 1px var(--dash-cyan, #71c8f4); }
	input[type='range']::-moz-range-thumb { width: 12px; height: 12px; border-radius: 50%; background: var(--dash-cyan, #71c8f4); border: 2px solid var(--dash-panel-alt, #111a2a); box-shadow: 0 0 0 1px var(--dash-cyan, #71c8f4); }
	.btn-reanalyze { display: flex; justify-content: center; align-items: center; gap: 5px; margin-top: 6px; width: 100%; padding: 10px; border: 1px solid var(--dash-control-line, #415e84); border-radius: 8px; background: var(--dash-blue, #5079c9); color: #fff; font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; }
}
</style>
