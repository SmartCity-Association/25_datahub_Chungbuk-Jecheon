<template>
  <dashboard-layout
    id="commerce"
    class="commerce-page"
    :title="`${areaProfile.shortName} 스마트도시 상권 활력 분석`"
  >
    <template #actions>
      <dashboard-help service="commerce" />
      <span
        v-if="bundle && selectedTab !== 'tourism'"
        class="commerce-data-badge"
      >기준: {{ baseDate }} · {{ bundle.regions.length }}개 행정동</span>
      <button
        type="button"
        class="assistant-context-button"
        @click="openAssistant('현재 화면을 설명해줘')"
      >
        현재 화면 설명
      </button>
    </template>
    <data-freshness
      v-if="bundle && !loading && !error && selectedTab !== 'tourism'"
      :meta="bundle.meta"
    >
      <template #actions>
        <dashboard-report-button service="commerce" :get-report="buildReport" />
      </template>
    </data-freshness>
    <BoundaryOverview v-if="error && !loading" />
    <div class="commerce-wrap">
      <nav
        class="commerce-tabs"
        aria-label="상권 분석 서비스"
      >
        <button
          v-for="option in menuOptions"
          :key="option.value"
          type="button"
          :class="{ active: selectedTab === option.value }"
          :aria-pressed="selectedTab === option.value"
          @click="selectedTab = option.value"
        >
          <span
            :class="['mdi', option.icon]"
            aria-hidden="true"
          />{{ option.title }}
        </button>
      </nav>
      <section class="commerce-content tab-info">
        <div
          v-if="loading"
          class="sk-card page-detail sk-loading"
          role="status"
        >
          상권 데이터를 불러오는 중입니다…
        </div>
        <div
          v-else-if="error"
          class="sk-card page-detail sk-error"
          role="alert"
        >
          <p>{{ error }}</p>
          <button
            type="button"
            class="assistant-context-button"
            @click="loadData"
          >
            다시 불러오기
          </button>
        </div>
        <!-- keep-alive: 탭 왕복 시 스코프·선택 상태와 지도(153개 폴리곤) 재생성 방지 -->
        <!-- (내부에 주석 노드가 있으면 단일 자식 규칙이 깨져 캐시가 무효화되므로 컴포넌트만 둔다) -->
        <keep-alive v-else-if="bundle">
          <commerce-diagnosis
            v-if="selectedTab === 'diagnosis'"
            ref="diagnosis"
            :bundle="bundle"
            @reload="loadData"
            @explore-industry="openIndustry"
          />
          <commerce-industry
            v-else-if="selectedTab === 'industry'"
            ref="industry"
            :bundle="bundle"
            :selection="industrySelection"
            @back-diagnosis="selectedTab = 'diagnosis'"
          />
          <commerce-tourism
            v-else-if="selectedTab === 'tourism'"
            :bundle="bundle"
          />
        </keep-alive>
      </section>
    </div>
  </dashboard-layout>
</template>

<script setup>
import BoundaryOverview from '@/components/map/BoundaryOverview.vue'
import { region as areaProfile } from '@/utils/region.mjs'
import { ref, shallowRef, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { reportDashboardReady } from '@/utils/dashboardEvents.mjs'
import { openAssistant } from '@/assistant/context'
import DashboardLayout from '@/components/layout/DashboardLayout.vue'
import DataFreshness from '@/components/visual/DataFreshness.vue'
import DashboardReportButton from '@/components/visual/DashboardReportButton.vue'
import DashboardHelp from '@/components/visual/DashboardHelp.vue'
import { normalizeCommerceBundle, requestCommerceData, formatPeriod } from '@/utils/commerceDatamart.mjs'
import CommerceDiagnosis from './components/CommerceDiagnosis.vue'
import CommerceIndustry from './components/CommerceIndustry.vue'
import CommerceTourism from './components/CommerceTourism.vue'

const menuOptions = [
	{ title: '상권 종합 활력 진단', value: 'diagnosis', icon: 'mdi-chart-box-outline' },
	{ title: '업종 맞춤 탐색', value: 'industry', icon: 'mdi-magnify' },
	{ title: '관광지·상권 분석', value: 'tourism', icon: 'mdi-map-marker-radius-outline' },
]
const selectedTab = ref('diagnosis')
const diagnosis = ref(null)
const industry = ref(null)
function buildReport() {
	const page = selectedTab.value === 'industry' ? industry.value : diagnosis.value
	if (!page) throw new Error('상권 데이터를 불러오는 중입니다. 잠시 후 다시 시도해 주세요.')
	return page.buildReport()
}
const industrySelection = shallowRef(null)
function openIndustry(selection) {
	industrySelection.value = { ...selection }
	selectedTab.value = 'industry'
}
const bundle = shallowRef(null)
const loading = ref(true)
const error = ref('')
const baseDate = computed(() => formatPeriod(bundle.value?.meta.period))
let controller
async function loadData() {
	controller?.abort()
	const current = new AbortController()
	controller = current
	loading.value = true
	error.value = ''
	bundle.value = null
	try {
		const data = await requestCommerceData('commerce', { signal: current.signal })
		if (!current.signal.aborted) bundle.value = normalizeCommerceBundle(data)
	} catch (cause) {
		if (!current.signal.aborted) error.value = cause.message || '상권 데이터를 불러오지 못했습니다.'
	} finally {
		if (!current.signal.aborted) loading.value = false
	}
	await nextTick()
	if (!current.signal.aborted && bundle.value && !error.value) reportDashboardReady('commerce')
}
onMounted(loadData)
onBeforeUnmount(() => controller?.abort())
</script>

<style lang="scss">
@use '@/assets/scss/partnerDashboard' as partner;

.commerce-page {
	.dashboard-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; }
	.assistant-context-button { padding: 7px 12px; border: 1px solid var(--dash-control-line); border-radius: 7px; background: var(--dash-selected); color: var(--dash-control-text); font-size: var(--dash-font-body); font-weight: 600; line-height: 1.5; }
	.assistant-context-button:hover { background: var(--dash-hover); }
	.commerce-wrap { width: 100%; min-width: 0; }
	.commerce-data-badge { color: var(--dash-muted); font-size: 13px; white-space: nowrap; }
	.commerce-tabs {
		display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 12px;
		button { word-break: keep-all; overflow-wrap: anywhere; }
		button { display: flex; align-items: center; gap: 8px; min-height: 40px; padding: 10px 16px; border: 1px solid var(--dash-line); border-radius: 8px; background: var(--dash-panel); color: var(--dash-muted); font-size: var(--dash-font-body); font-weight: 600; cursor: pointer; line-height: 1.5; }
		button.active { color: #fff; border-color: var(--dash-control-line); background: var(--dash-blue); }
		.mdi { font-size: 18px; }
	}
	.commerce-content.tab-info { padding: 0; background: transparent; }

	.sk-card {
		background: var(--dash-panel);
		border: 1px solid var(--dash-line);
		border-radius: 12px;
		padding: 14px 16px;
		box-shadow: none;
		min-width: 0;
	}
	.card-hd {
		display: flex;
		align-items: center;
		justify-content: space-between;
		flex-wrap: wrap;
		gap: 8px;
		margin-bottom: 10px;
		.hd-left { display: flex; align-items: center; gap: 6px; }
		h3 { font-size: var(--dash-font-section); font-weight: 600; margin: 0; color: var(--dash-text); line-height: 1.5; }
	}
	.hd-unit { font-size: 13px; color: var(--dash-muted); font-weight: 500; }
	.hd-focus { font-size: 13px; font-weight: 500; color: var(--dash-cyan); }
	button:focus-visible, select:focus-visible { outline: 2px solid var(--dash-cyan); outline-offset: 3px; }
	select { color-scheme: dark; }

	.sk-loading {
		text-align: center;
		padding: 120px 0;
		color: var(--font_sub);
		.spinner-border { color: var(--active); width: 2.4rem; height: 2.4rem; }
		p { margin-top: 16px; }
	}
	.sk-error { padding: 80px 24px; text-align: center; color: var(--error); font-weight: 600; }
	@include partner.chrome;
}
@media (max-width: 767px) {
	.commerce-page {
		.commerce-tabs .mdi { display: none; }
		.commerce-tabs { gap: 6px; button { flex: 1; justify-content: center; font-size: var(--dash-font-body); padding: 8px; font-weight: 600; line-height: 1.5; } }
		.card-hd { flex-wrap: wrap; gap: 8px; }
		.sk-card { padding: 14px; }
	}
}
</style>
