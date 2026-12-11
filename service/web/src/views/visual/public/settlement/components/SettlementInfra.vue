<template>
  <section
    class="settlement-infra sk-card"
    aria-label="지역 인프라 현황"
  >
    <div class="card-hd">
      <h3>인프라 현황</h3>
      <div class="infra-heading">
        <span class="hd-focus">{{ focusName }}</span>
        <span
          v-if="dong?.score != null"
          class="infra-score"
        >{{ reference ? '가중평균 지수' : '종합지수' }} {{ formatValue(dong.score, 2) }}<template v-if="dong.rank != null"> · {{ dong.rank }}위</template></span>
      </div>
    </div>
    <div
      class="infra-tabs"
      aria-label="인프라 보기"
    >
      <button
        type="button"
        :class="{ active: activeTab === 'facilities' }"
        :aria-pressed="activeTab === 'facilities'"
        @click="activeTab = 'facilities'"
      >
        생활 인프라
      </button>
      <button
        type="button"
        :class="{ active: activeTab === 'details' }"
        :aria-pressed="activeTab === 'details'"
        @click="activeTab = 'details'"
      >
        인구·주거·경제 상세
      </button>
    </div>
    <div class="pop-row">
      <span class="pop-label">인구</span>
      <div class="pop-seg">
        <button
          type="button"
          :class="{ active: populationMode === 'reg' }"
          :aria-pressed="populationMode === 'reg'"
          @click="$emit('update:populationMode', 'reg')"
        >
          주민등록
        </button>
        <button
          type="button"
          :class="{ active: populationMode === 'live' }"
          :aria-pressed="populationMode === 'live'"
          @click="$emit('update:populationMode', 'live')"
        >
          생활인구
        </button>
      </div>
      <span class="pop-meta">{{ populationMode === 'reg' ? '주민등록인구 총계' : '생활인구 월평균' }}</span>
      <span class="pop-val"><strong>{{ formatValue(popValue, populationMode === 'live' ? 2 : 0) }}</strong><template v-if="popValue != null"> 명</template></span>
    </div>
    <div
      v-if="activeTab === 'facilities'"
      class="infra-cells"
    >
      <div
        v-for="item in facilities"
        :key="item.key"
        class="infra-cell"
        :class="{ 'infra-total': item.key === 'total' }"
      >
        <span
          class="ic-chip"
          :style="{ color: item.color, background: `${item.color}20` }"
        ><span
          class="mdi"
          :class="item.icon"
          aria-hidden="true"
        /></span>
        <div class="ic-body">
          <b>{{ formatValue(dong?.infra[item.key]) }}<small v-if="dong?.infra[item.key] != null">{{ item.unit }}</small></b>
          <span class="ic-label">{{ item.label }}</span>
          <span
            v-if="dong?.baseline"
            class="ic-compare"
            :class="comparisonClass(dong?.infra[item.key], dong?.baseline.infra[item.key])"
          >{{ compare(dong?.infra[item.key], dong?.baseline.infra[item.key]) }}</span>
        </div>
      </div>
    </div>
    <div
      v-else
      class="infra-cells detail-cells"
    >
      <div
        v-for="item in details"
        :key="item.key"
        class="infra-cell detail-cell"
      >
        <span class="ic-label">{{ item.label }}</span>
        <b>{{ formatValue(dong?.details[item.key], item.digits) }}<small v-if="dong?.details[item.key] != null">{{ item.unit }}</small></b>
        <span
          v-if="dong?.province && ['buildingAge', 'farmland'].includes(item.key)"
          class="ic-compare"
        >{{ areaProfile.shortName }} 읍면동 평균</span>
        <span
          v-else-if="dong?.baseline"
          class="ic-compare"
          :class="comparisonClass(dong?.details[item.key], dong?.baseline.details[item.key])"
        >{{ compare(dong?.details[item.key], dong?.baseline.details[item.key], item.unit === '%') }}</span>
      </div>
    </div>
    <div class="infra-baseline">
      <span>{{ dong?.province ? `${areaProfile.name} ${areaProfile.districts.length}개 ${areaProfile.districtLabel} 전체` : `${dong?.baselineLabel || areaProfile.shortName + ' 평균'} 대비` }}</span>
      <span
        v-if="activeTab === 'facilities'"
        title="병원·의원, 노인복지시설, 교육시설, 공원, 체육시설 합계"
      >생활 인프라 합계 <span
        class="mdi mdi-information-outline"
        aria-hidden="true"
      /></span>
    </div>
  </section>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { computed, ref } from 'vue'
import { INFRA } from '@/utils/settlement'
import { SETTLEMENT_DETAIL_FIELDS } from '@/utils/settlementDatamart.mjs'
import { formatDisplayNumber } from '@/utils/displayNumber.mjs'
const props = defineProps({ dong: { type: Object, default: null }, focusName: { type: String, default: '' }, populationMode: { type: String, default: 'reg' }, reference: Boolean })
defineEmits(['update:populationMode'])
const activeTab = ref('facilities')
const facilities = [...INFRA, { key: 'total', label: '생활 인프라 합계', icon: 'mdi-view-grid-outline', color: '#65e5ff', unit: '개' }]
const details = SETTLEMENT_DETAIL_FIELDS
const popValue = computed(() => props.populationMode === 'reg' ? props.dong?.popReg : props.dong?.popLive)
function formatValue(value, digits = 0) { return formatDisplayNumber(value, digits) }
function compare(value, average, percentage = false) {
  if (value == null || average == null) return '—'
  if (average === 0 && !percentage) return '평균 0'
  const delta = percentage ? value - average : (value / average - 1) * 100
  return `${delta > 0 ? '▲' : delta < 0 ? '▼' : ''} ${formatDisplayNumber(Math.abs(delta))}${percentage ? '%p' : '%'}`
}
function comparisonClass(value, average) { return value == null || average == null ? '' : value > average ? 'above' : value < average ? 'below' : '' }
</script>

<style lang="scss">
.settlement-infra {
  .infra-heading { display: flex; flex-wrap: wrap; justify-content: flex-end; align-items: baseline; gap: 3px 7px; text-align: right; }
  .infra-score { font-size: 13px; color: var(--dash-muted, #9db2c7); }
  .infra-tabs { display: flex; gap: 6px; margin: 6px 0 10px; }
  .infra-tabs button { padding: 4px 6px; border: 0; border-bottom: 2px solid transparent; background: transparent; color: var(--dash-muted, #9db2c7); font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; }
  .infra-tabs button.active { color: var(--dash-cyan, #71c8f4); border-bottom-color: var(--dash-cyan, #71c8f4); }
  .pop-row { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 0 0 12px; }
  .pop-label { color: var(--dash-muted, #9db2c7); font-size: 13px; }
  .pop-seg { display: inline-flex; padding: 2px; background: var(--dash-panel-alt, #111a2a); border-radius: 6px; }
  .pop-seg button { padding: 5px 8px; border: 0; border-radius: 5px; background: transparent; color: var(--dash-muted, #9db2c7); font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; }
  .pop-seg button.active { background: var(--dash-blue, #5079c9); color: #fff; }
  .pop-meta { color: var(--dash-muted, #9db2c7); font-size: 13px; }
  .pop-val { margin-left: auto; color: var(--dash-muted, #9db2c7); font-size: 13px; }
  .pop-val strong { color: var(--dash-text, #e7eef6); font-size: 24px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .infra-cells { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 7px; }
  .infra-cell { display: flex; align-items: center; gap: 7px; min-width: 0; padding: 9px 8px; border: 1px solid var(--dash-line, #283952); border-radius: 9px; background: var(--dash-panel-alt, #111a2a); }
  .infra-total { border-color: var(--dash-control-line, #415e84); background: var(--dash-selected, #1b2942); }
  .ic-chip { display: grid; place-items: center; flex-shrink: 0; width: 28px; height: 28px; border-radius: 8px; font-size: 14px; }
  .ic-body { display: flex; flex-direction: column; min-width: 0; gap: 1px; }
  .infra-cell b { color: var(--dash-text, #e7eef6); font-size: 20px; font-weight: 600; line-height: 1.3; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
  .infra-cell small { color: var(--dash-muted, #9db2c7); font-size: 13px; font-weight: 500; margin-left: 1px; }
  .ic-label { color: var(--dash-muted, #9db2c7); font-size: 13px; line-height: 1.4; }
  .ic-compare { color: var(--dash-muted, #9db2c7); font-size: 13px; line-height: 1.3; margin-top: 1px; }
  .ic-compare.above { color: #5be3a8; }
  .ic-compare.below { color: #ff9aa8; }
  .detail-cell { flex-direction: column; align-items: flex-start; gap: 7px; }
  .infra-baseline { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 5px; margin-top: 10px; color: var(--dash-muted, #9db2c7); font-size: 13px; }
}
@media (max-width: 1280px) { .settlement-infra .infra-cells { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 600px) {
  .settlement-infra .pop-meta { order: 3; width: 100%; }
  .settlement-infra .infra-tabs { gap: 12px; }
}
</style>
