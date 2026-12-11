<template>
  <div class="commerce-trends">
    <div class="card-hd">
      <div class="hd-left">
        <h3>주요 동향 분석 (카드·인구·점포)</h3>
      </div>
      <span class="hd-unit">{{ scopeName }} · {{ baseDate }}</span>
    </div>
    <p class="tr-note">
      카드 월별 차트는 해당 월 매출, 업종·성별·연령·요일은 분석기간 누계입니다. 생활인구는 월·시간대별 평균이며 이동 인구와 다릅니다. 점포는 KSIC에 연결된 인허가 점포입니다.
    </p>
    <p
      v-if="loading"
      class="tr-state"
      role="status"
    >
      선택 지역의 분포를 불러오는 중입니다…
    </p>
    <div
      v-else-if="error"
      class="tr-state"
      role="alert"
    >
      {{ error }} <button
        type="button"
        @click="loadRows"
      >
        다시 불러오기
      </button>
    </div>
    <div
      v-else
      class="tr-grid"
    >
      <trend-panel
        title="카드 매출 현황"
        unit="단위: 억원"
        :tabs="cardTabs"
        :charts="charts.card"
      />
      <trend-panel
        title="생활인구 현황"
        unit="단위: 만명"
        :tabs="popTabs"
        :charts="charts.population"
      />
      <trend-panel
        title="업종별 상가 수"
        unit="단위: 개"
        :tabs="storeTabs"
        :charts="charts.stores"
      />
    </div>
  </div>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { ref, shallowRef, computed, watch, onBeforeUnmount } from 'vue'
import { formatPeriod, requestCommerceData, buildCommerceTrends, scopeRegions, distributionRowsForPeriod } from '@/utils/commerceDatamart.mjs'
import TrendPanel from './TrendPanel.vue'

const props = defineProps({
	bundle: { type: Object, required: true },
	scope: { type: String, default: 'ALL' },
	dong: { type: String, default: null },
	scopeName: { type: String, default: `${areaProfile.shortName} 전체` },
})
const baseDate = computed(() => formatPeriod(props.bundle.meta.period))
const rows = shallowRef([])
const loading = ref(true)
const error = ref('')
const industries = computed(() => {
	const codes = new Set(scopeRegions(props.bundle.regions, props.scope, props.dong).map(row => row.code))
	return props.bundle.industries.filter(row => codes.has(String(row.mois_dong_cd)))
})
const charts = computed(() => buildCommerceTrends(rows.value, industries.value))
let controller
async function loadRows() {
	controller?.abort()
	const current = new AbortController()
	controller = current
	rows.value = []; error.value = ''; loading.value = true
	try {
		const payload = await requestCommerceData('commerce/distributions', {
			signal: current.signal,
			params: { aggregate: true, period: props.bundle.meta.period, dong: props.dong, sigun: !props.dong && props.scope !== 'ALL' ? props.scope : null },
		})
		const data = distributionRowsForPeriod(payload, props.bundle.meta.period)
		if (!current.signal.aborted) rows.value = data
	} catch (cause) {
		if (!current.signal.aborted) error.value = cause.message || '분포 자료를 불러오지 못했습니다.'
	} finally {
		if (!current.signal.aborted) loading.value = false
	}
}
watch(() => [props.scope, props.dong, props.bundle.meta.period], loadRows, { immediate: true })
onBeforeUnmount(() => controller?.abort())
const cardTabs = [
	{ key: 'monthly', label: '월별' }, { key: 'category', label: '업종' },
	{ key: 'gender', label: '성별' }, { key: 'age', label: '연령대' }, { key: 'weekday', label: '요일' },
]
const popTabs = [
	{ key: 'monthly', label: '월별' }, { key: 'hourly', label: '시간대' },
	{ key: 'purpose', label: '이동 목적' }, { key: 'origin', label: '출발 지역' },
]
const storeTabs = [
	{ key: 'major', label: '대분류' }, { key: 'middle', label: '중분류' }, { key: 'minor', label: '소분류' },
	{ key: 'openClose', label: '개폐업' }, { key: 'period', label: '영업기간' },
]
</script>

<style lang="scss">
.commerce-trends {
	.tr-note, .tr-state { font-size: 13px; color: var(--dash-muted); line-height: 1.7; margin-bottom: 14px; }
	.tr-state button { color: var(--dash-cyan); background: var(--dash-selected); border: 1px solid var(--dash-control-line); border-radius: 6px; padding: 6px 10px; margin-left: 8px; font-size: var(--dash-font-body); font-weight: 500; }
	.tr-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 24px;
	}
}
@media (max-width: 1200px) {
	.commerce-trends .tr-grid { grid-template-columns: 1fr; }
}
</style>
