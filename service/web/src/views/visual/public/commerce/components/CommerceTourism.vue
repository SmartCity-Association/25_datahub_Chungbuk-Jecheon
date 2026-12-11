<template>
  <div class="commerce-tourism page-detail">
    <data-freshness
      v-if="target && tourismDataset && !tourismLoading && !tourismError"
      :meta="tourismDataset.meta"
      source-name="관광지·상권"
    >
      <template #actions>
        <dashboard-report-button service="commerce" :get-report="buildReport" />
      </template>
    </data-freshness>
    <div v-if="!target" class="sk-card tourism-map-state" role="status">
      {{ tourismLoading ? '대상지를 불러오는 중입니다…' : tourismError || '등록된 분석 대상지가 없습니다.' }}
      <button v-if="tourismError" type="button" @click="loadTourism">다시 불러오기</button>
    </div>
    <template v-else>
    <div class="sk-card tourism-controls">
      <span class="control-label">분석</span>
      <div
        class="tourism-toggle"
        role="group"
        aria-label="관광지·상권 유형"
      >
        <button
          type="button"
          :class="{ on: targetType === 'tourism' }"
          :aria-pressed="targetType === 'tourism'"
          :disabled="!targets.some(item => item.type === 'tourism')"
          @click="changeType('tourism')"
        >
          관광지 분석
        </button>
        <button
          type="button"
          :class="{ on: targetType === 'commerce' }"
          :aria-pressed="targetType === 'commerce'"
          :disabled="!targets.some(item => item.type === 'commerce')"
          @click="changeType('commerce')"
        >
          상권 분석
        </button>
      </div>
      <label for="tourism-target">대상지</label>
      <select
        id="tourism-target"
        :value="targetId"
        @change="selectTarget($event.target.value)"
      >
        <option
          v-for="item in targetOptions"
          :key="item.id"
          :value="item.id"
        >
          {{ item.name }}
        </option>
      </select>
      <span class="tourism-location">{{ target.region }}</span>
      <button
        type="button"
        class="tourism-reset"
        @click="reset"
      >
        <span class="mdi mdi-refresh" /> 초기화
      </button>
    </div>
    <div class="tourism-workspace">
      <section class="sk-card tourism-map-card">
        <div class="card-hd">
          <div class="hd-left">
            <h3>대상지 위치</h3><span class="tourism-chip">{{ target.name }}</span>
          </div><span class="hd-unit">{{ targetCity }} · 관광지 {{ targetCounts[0] }}곳 · 상권 {{ targetCounts[1] }}곳</span>
        </div>
        <div
          v-if="mapLoading"
          class="tourism-map-state"
          role="status"
        >
          지도를 불러오는 중입니다…
        </div>
        <div
          v-else-if="mapError"
          class="tourism-map-state"
          role="alert"
        >
          {{ mapError }}<button
            type="button"
            class="tourism-reset"
            @click="loadMap"
          >
            다시 불러오기
          </button>
        </div>
        <commerce-analysis-map
          v-else
          :features="mapFeatures"
          :style-by-code="mapStyles"
          :tip-by-code="mapTips"
          :overlays="mapLabels"
          :selected-code="target.dong"
          :markers="facilityMarkers"
          @select="selectDong"
        >
          <div class="tourism-map-key">
            <i :style="{ background: target.color }" />{{ target.region }}<span>소재 행정동</span>
          </div>
        </commerce-analysis-map>
        <p
          v-if="mapSelectionMessage"
          class="tourism-selection-message"
          role="status"
        >
          {{ mapSelectionMessage }}
        </p>
        <div
          class="tourism-targets"
          role="group"
          aria-label="분석 대상지 선택"
        >
          <button
            v-for="item in targets"
            :key="item.id"
            type="button"
            :class="{ selected: item.id === targetId }"
            :aria-pressed="item.id === targetId"
            @click="selectTarget(item.id)"
          >
            <i :style="{ background: item.color }" />{{ item.name }}
          </button>
        </div>
        <details class="tourism-facilities">
          <summary>주변 시설 찾기</summary>
          <data-freshness
            v-if="facilityMeta && !facilityLoading && !facilityError"
            label="시설 정보"
            :meta="facilityMeta"
          />
          <input
            v-model="facilitySearch"
            type="search"
            aria-label="시설명 검색"
            placeholder="시설명을 검색하세요"
          >
          <p
            v-if="facilityLoading"
            role="status"
          >
            시설을 불러오는 중입니다…
          </p>
          <p
            v-else-if="facilityError"
            role="alert"
          >
            {{ facilityError }} <button
              type="button"
              @click="loadFacilities"
            >
              다시 불러오기
            </button>
          </p>
          <div
            v-else
            class="tourism-facility-results"
          >
            <button
              v-for="item in searchFacilities"
              :key="item.key"
              type="button"
              :aria-pressed="selectedFacility?.key === item.key"
              @click="selectedFacility = item"
            >
              {{ item.name }}<small>{{ item.region }}</small>
            </button><p v-if="!searchFacilities.length">
              검색 결과가 없습니다.
            </p>
          </div>
        </details>
      </section>
      <aside
        class="tourism-analysis-panel"
        aria-label="관광지·상권 상세 분석"
        tabindex="0"
      >
        <section class="sk-card">
          <div class="card-hd">
            <h3>상세 현황</h3><span class="hd-unit">{{ target.name }}</span>
          </div>
          <p
            v-if="tourismError"
            role="alert"
            class="tourism-load-error"
          >
            {{ tourismError }} <button
              type="button"
              class="tourism-reset"
              @click="loadTourism"
            >
              다시 불러오기
            </button>
          </p>
          <div
            class="tourism-kpis"
            :aria-busy="tourismLoading"
          >
            <div
              v-for="item in metricCards"
              :key="item.label"
            >
              <span :title="item.description">{{ item.label }}</span><strong>{{ formatNumber(item.value, item.digits) }}<small>{{ item.unit }}</small></strong>
              <small
                v-if="item.period && item.period !== '관측기간 미제공'"
                class="tourism-metric-period"
              >{{ item.period }}</small>
            </div>
          </div>
        </section>
        <section
          v-for="panel in displayPanels"
          :key="panel.key"
          class="sk-card tourism-chart-panel"
        >
          <div class="card-hd">
            <h3>{{ panel.displayTitle }}</h3><span class="hd-unit">{{ panel.period === '관측기간 미제공' ? panel.unit : `${panel.period} · ${panel.unit}` }}</span>
          </div>
          <div
            class="tourism-chart-tabs"
            role="group"
            :aria-label="`${panel.title} 보기 전환`"
          >
            <button
              v-for="tab in panel.tabs"
              :key="tab"
              type="button"
              :class="{ on: chartTabs[panel.key] === tab }"
              :aria-pressed="chartTabs[panel.key] === tab"
              @click="chartTabs[panel.key] = tab"
            >
              {{ tab }}
            </button>
          </div>
          <div
            v-if="panel.hasData"
            class="tourism-chart"
          >
            <component
              :is="panel.key === 'population' ? Line : Bar"
              :data="panel.data"
              :options="panel.options"
              :aria-label="`${target.name} ${panel.displayTitle}`"
              role="img"
            />
          </div>
          <div
            v-else
            class="tourism-empty"
            role="status"
          >
            {{ tourismLoading ? '집계 자료를 불러오는 중입니다…' : `${target.name} ${chartTabs[panel.key]} 집계 자료가 없습니다.` }}
          </div>
        </section>
      </aside>
    </div>
    <section class="sk-card tourism-comparison">
      <div class="card-hd">
        <h3>대상지별 주말 집중도 비교</h3><span class="hd-unit">가로: 주말 방문자 매출 비중(%) · 세로: 주말 생활인구 비중(%)</span>
      </div><div
        v-if="comparisonRows.length"
        class="tourism-comparison-chart"
      >
        <Scatter
          :data="comparisonData"
          :options="comparisonOptions"
          aria-label="대상지별 주말 방문자 매출 및 생활인구 비중"
          role="img"
        />
      </div><div
        v-else
        class="tourism-comparison-empty"
      >
        {{ tourismLoading ? '집계 자료를 불러오는 중입니다…' : '대상지별 집계 자료가 없습니다.' }}
      </div><div
        class="tourism-targets"
        role="group"
        aria-label="주말 비교 대상 선택"
      >
        <button
          v-for="item in targets"
          :key="item.id"
          type="button"
          :class="{ selected: item.id === targetId }"
          :aria-pressed="item.id === targetId"
          @click="selectTarget(item.id)"
        >
          <i :style="{ background: item.color }" />{{ item.name }}
        </button>
      </div>
    </section>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef } from 'vue'
import { Bar, Line, Scatter } from 'vue-chartjs'
import { Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, BarElement, Tooltip, Legend } from 'chart.js'
import { useAssistantContext } from '@/assistant/context'
import { loadBoundaries, featureCentroid } from '@/utils/boundaries'
import { commerceBoundaryCode, escapeHtml, requestCommerceData, normalizeFacilities, formatNumber } from '@/utils/commerceDatamart.mjs'
import { COMMERCE_FACILITY_TYPES, commerceFacilityMarkers } from '@/utils/commerceDiagnosis.mjs'
import { normalizeTourismPayload, tourismTargetData, tourismComparison, tourismPeriodLabel, tourismDateLabel } from '@/utils/commerceTourism.mjs'
import { JECHON_TARGETS as targets, tourismTargetSelection } from './tourismTargets.mjs'
import CommerceAnalysisMap from './CommerceAnalysisMap.vue'
import DataFreshness from '@/components/visual/DataFreshness.vue'
import DashboardReportButton from '@/components/visual/DashboardReportButton.vue'
import { commerceReportChart, reportMetric } from '../report.mjs'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Tooltip, Legend)
const props = defineProps({ bundle: { type: Object, required: true } })
const targetId = ref('')
const targetType = ref('tourism')
const mapSelectionMessage = ref('')
const target = computed(() => targets.find(item => item.id === targetId.value) || targets[0])
const targetOptions = computed(() => targets.filter(item => item.type === targetType.value))
const chartPanels = [
 { key: 'cctv', title: 'CCTV 통과 차량', unit: '대', tabs: ['전체', '평일', '주말'] },
 { key: 'population', title: '생활인구', unit: '명', tabs: ['월별', '시간대'] },
 { key: 'card', title: '카드매출', unit: '억원', tabs: ['월별', '업종별', '성별', '연령대'] },
]
const chartTabs = reactive(Object.fromEntries(chartPanels.map(panel => [panel.key, panel.tabs[0]])))
const tourismDataset = shallowRef(null)
const tourismLoading = ref(false)
const tourismError = ref('')
const targetStats = computed(() => tourismTargetData(tourismDataset.value, target.value))
const metricCards = computed(() => [
 { label: '일평균 통과 차량', unit: '대', value: targetStats.value.metrics.cctvAverage, digits: 2, period: targetStats.value.cctvPeriodLabel, description: `CCTV ${targetStats.value.cctvCameras.length}개 관측지점의 차량 대수 합계 ÷ 관측일 ${targetStats.value.cctvDates.length}일` },
 { label: '기간 생활인구 합계', unit: '명', value: targetStats.value.metrics.populationTotal, digits: 0, period: targetStats.value.periodLabel, description: '월별 평일·주말 생활인구 원천 합계' },
 { label: '외지인 매출 비중', unit: '%', value: targetStats.value.metrics.visitorSalesShare, digits: 2, period: targetStats.value.periodLabel, description: '월별 거주자·방문자 카드매출 합계 중 방문자 매출 비중' },
 { label: '주말 방문자 매출 비중', unit: '%', value: targetStats.value.metrics.weekendVisitorSalesShare, digits: 2, description: '방문자 카드매출 중 주말 비중. 원천 정의상 방문자 매출이 없으면 전체 매출 기준' },
])
const chartBaseOptions = {
 responsive: true, maintainAspectRatio: false,
 plugins: { legend: { position: 'bottom', labels: { color: '#8ea6bf', boxWidth: 10, font: { size: 12 } } } },
 scales: { x: { grid: { color: '#12304c' }, ticks: { color: '#8ea6bf', maxRotation: 45, font: { size: 12 } } }, y: { beginAtZero: true, grid: { color: '#12304c' }, ticks: { color: '#8ea6bf', font: { size: 12 } } } },
}
const displayPanels = computed(() => chartPanels.map(panel => {
 const tab = chartTabs[panel.key]
 const source = targetStats.value.charts[panel.key]?.[tab] || { labels: [], datasets: [] }
 const data = { ...source, labels: source.labels.map(label => panel.key === 'cctv' ? tourismDateLabel([label]) : tab === '월별' ? `${label.slice(0, 4)}.${label.slice(4)}` : tab === '시간대' ? `${label}시` : label) }
 const period = panel.key === 'cctv' ? targetStats.value.cctvPeriodLabel : tab === '월별' ? targetStats.value.periodLabel : panel.key === 'card' && ['성별', '연령대'].includes(tab) ? tourismPeriodLabel(targetStats.value.demographicPeriods) : '관측기간 미제공'
 const displayTitle = panel.key === 'population' ? `생활인구 · ${tab === '월별' ? '월별 합계' : '시간대 평균'}` : panel.key === 'card' && tab === '업종별' ? '카드매출 · 상위 10업종' : panel.title
 const digits = panel.key === 'card' || (panel.key === 'population' && tab === '시간대') ? 2 : 0
 const options = {
  ...chartBaseOptions,
  scales: { ...chartBaseOptions.scales, y: { ...chartBaseOptions.scales.y, ticks: { ...chartBaseOptions.scales.y.ticks, callback: value => formatNumber(value, digits), ...(digits === 0 ? { precision: 0 } : {}) } } },
  plugins: { ...chartBaseOptions.plugins, tooltip: { callbacks: { label: context => `${context.dataset.label}: ${formatNumber(context.parsed.y, digits)}${panel.unit}` } } },
 }
 if (panel.key === 'cctv') options.scales.x = { ...chartBaseOptions.scales.x, ticks: { ...chartBaseOptions.scales.x.ticks, maxTicksLimit: 7 } }
 return { ...panel, displayTitle, period, data, options, hasData: source.datasets.some(series => series.data.some(Number.isFinite)) }
}))
const comparisonRows = computed(() => tourismComparison(tourismDataset.value, targets))
const comparisonData = computed(() => ({ datasets: comparisonRows.value.map(row => ({ label: row.name, data: [row], backgroundColor: row.color, borderColor: row.id === targetId.value ? '#fff' : row.color, borderWidth: 2, pointRadius: row.id === targetId.value ? 8 : 6, pointHoverRadius: 9 })) }))
const comparisonOptions = {
 ...chartBaseOptions,
 scales: Object.fromEntries(['x', 'y'].map(axis => [axis, { ...chartBaseOptions.scales[axis], min: 0, max: 100, ticks: { ...chartBaseOptions.scales[axis].ticks, callback: value => `${formatNumber(value)}%` } }])),
 plugins: { legend: { display: false }, tooltip: { callbacks: {
  title: contexts => contexts[0]?.raw.name || '',
  label: context => [`주말 방문자 매출: ${formatNumber(context.raw.x, 2)}%`, `주말 생활인구: ${formatNumber(context.raw.y, 2)}%`, `활력 유형: ${context.raw.vitalityType || '미제공'}`, `총매출: ${formatNumber(context.raw.totalSalesEok, 2)}억원`],
 } } },
 onClick: (_event, elements) => { const row = comparisonRows.value[elements[0]?.datasetIndex]; if (row) selectTarget(row.id) },
}
let tourismController
async function loadTourism() {
 tourismController?.abort(); const current = new AbortController(); tourismController = current
 tourismLoading.value = true; tourismError.value = ''; tourismDataset.value = null
 try {
  const payload = await requestCommerceData('commerce/tourism', { signal: current.signal })
  if (!current.signal.aborted) {
   tourismDataset.value = normalizeTourismPayload(payload)
   selectTarget(targetId.value && targets.some(item => item.id === targetId.value) ? targetId.value : targets[0]?.id)
  }
 } catch (error) { if (!current.signal.aborted) tourismError.value = '대상지 집계를 불러오지 못했습니다.' }
 finally { if (tourismController === current) tourismLoading.value = false }
}
function selectTarget(id) { const next = targets.find(item => item.id === id); if (next) { targetId.value = id; targetType.value = next.type; selectedFacility.value = null; mapSelectionMessage.value = '' } }
function changeType(type) { selectTarget(targets.find(item => item.type === type)?.id) }
function selectDong(code) {
 const item = targetOptions.value.find(item => item.dong === code)
 if (item) selectTarget(item.id)
 else mapSelectionMessage.value = `선택한 지역은 ${targetType.value === 'tourism' ? '관광지' : '상권'} 분석 대상이 아닙니다. 표시된 대상지를 선택해 주세요.`
}
function reset() { selectTarget(targets[0]?.id); facilitySearch.value = ''; for (const panel of chartPanels) chartTabs[panel.key] = panel.tabs[0] }
const allFeatures = shallowRef([])
const mapLoading = ref(true)
const mapError = ref('')
const tourismDistrict = '43150'
const targetCity = '제천시'
const targetCounts = computed(() => ['tourism', 'commerce'].map(type => targets.filter(item => item.type === type).length))
const mapFeatures = computed(() => allFeatures.value.filter(feature => String(feature.properties.adm_cd).startsWith(tourismDistrict)))
const mapStyles = computed(() => Object.fromEntries(mapFeatures.value.map(feature => [feature.properties.adm_cd, { fillColor: feature.properties.adm_cd === target.value.dong ? target.value.color : '#173c58', fillOpacity: .42, strokeColor: '#53758f', strokeWeight: 1 }])))
const mapTips = computed(() => Object.fromEntries(mapFeatures.value.map(feature => {
 const region = props.bundle.regions.find(row => row.code === feature.properties.adm_cd)
 return [feature.properties.adm_cd, `<div style="padding:8px 12px;color:#e7eef6">${escapeHtml(region ? `${region.sgg} ${region.name}` : '')}</div>`]
})))
const mapLabels = computed(() => mapFeatures.value.map(feature => {
 const point = featureCentroid(feature), region = props.bundle.regions.find(row => row.code === feature.properties.adm_cd)
 return point && region ? { ...point, html: escapeHtml(region.name) } : null
}).filter(Boolean))
let alive = true
async function loadMap() {
 mapLoading.value = true; mapError.value = ''
 try { const data = await loadBoundaries(); if (alive) allFeatures.value = (data.features || []).map(feature => ({ ...feature, properties: { ...feature.properties, adm_cd: commerceBoundaryCode(feature) } })) }
 catch (error) { if (alive) mapError.value = '지도를 불러오지 못했습니다.' }
 finally { if (alive) mapLoading.value = false }
}
const facilities = shallowRef([])
const facilityMeta = shallowRef(null)
const facilityLoading = ref(false)
const facilityError = ref('')
const facilitySearch = ref('')
const selectedFacility = shallowRef(null)
const searchFacilities = computed(() => facilities.value.filter(item => item.sigunCode === tourismDistrict && `${item.name} ${item.region}`.includes(facilitySearch.value.trim())).slice(0, 30))
const facilityMarkers = computed(() => commerceFacilityMarkers(selectedFacility.value ? [selectedFacility.value] : [], props.bundle.regions, COMMERCE_FACILITY_TYPES.map(type => type.key)))
let controller
async function loadFacilities() {
 controller?.abort(); const current = new AbortController(); controller = current
 facilityLoading.value = true; facilityError.value = ''; facilities.value = []; selectedFacility.value = null
 facilityMeta.value = null
 try {
  const payload = await requestCommerceData('facilities', { signal: current.signal, params: { service: 'commerce', period: props.bundle.meta.period } })
  if (!Array.isArray(payload.rows) || String(payload.meta.period) !== props.bundle.meta.period) throw new Error('시설을 불러오지 못했습니다.')
  if (!current.signal.aborted) {
   facilities.value = normalizeFacilities(payload.rows, props.bundle.regions, props.bundle.meta.period, payload.meta)
   facilityMeta.value = payload.meta
  }
 } catch (error) { if (!current.signal.aborted) facilityError.value = '시설을 불러오지 못했습니다.' }
 finally { if (controller === current) facilityLoading.value = false }
}
onMounted(() => { loadMap(); loadFacilities(); loadTourism() })
onBeforeUnmount(() => { alive = false; controller?.abort(); tourismController?.abort() })
const chartContextSections = computed(() => displayPanels.value.filter(panel => panel.hasData).flatMap(panel => panel.data.datasets.map((series, index) => {
 const points = panel.data.labels.map((label, point) => ({ label, value: series.data[point] ?? '집계 자료 없음' }))
 // Keep the full chart on screen; a recent fortnight leaves room for the other
 // chart series and a 2,000-character question within the provider's 10,000 limit.
 const items = panel.key === 'cctv' ? points.filter(point => typeof point.value === 'number').slice(-14) : points
 return { id: `tourism-${panel.key}-${index}`, label: `${panel.displayTitle} · ${chartTabs[panel.key]} · ${series.label} (${panel.unit})`, scope: target.value.name,
  period: panel.key === 'cctv' && items.length ? `${items[0].label}–${items.at(-1).label}` : panel.period,
  ...(panel.key === 'cctv' ? { note: `일별 관측지점 합계. 현재 탭의 최근 ${items.length}개 관측일입니다.` } : {}), items }
})))
function buildReport() {
	if (!tourismDataset.value || tourismLoading.value || tourismError.value) throw new Error('대상지 집계를 불러온 뒤 다시 시도해 주세요.')
	const place = target.value, stats = targetStats.value
	const chartPanels = displayPanels.value.filter(panel => panel.hasData)
	const charts = chartPanels.map(panel => {
		const period = panel.period === '관측기간 미제공' ? '' : panel.period
		const title = [panel.displayTitle, chartTabs[panel.key], period].filter(Boolean).join(' · ')
		return commerceReportChart(title, panel.data, panel.unit, panel.key === 'population' || panel.key === 'cctv' && panel.data.labels.length > 30 ? 'line' : 'bar')
	})
	return {
		title: '관광지·상권 분석 보고서', subtitle: place.name + ' · ' + place.region,
		conditions: [
			{ label: '대상지', value: place.name }, { label: '소재지', value: place.region },
			{ label: '유형', value: place.type === 'tourism' ? '관광지' : '상권' },
			{ label: '생활인구·매출 관측기간', value: stats.periodLabel }, { label: 'CCTV 관측기간', value: stats.cctvPeriodLabel },
			{ label: '선택한 차트', value: displayPanels.value.map(panel => panel.title + ' (' + chartTabs[panel.key] + ')').join(' · ') },
		],
		sections: [
			{ title: '대상지 상세 현황', description: place.region + ' · ' + place.name,
				metrics: metricCards.value.map(item => reportMetric(item.label, item.value, item.unit, item.digits)) },
			{ title: '차량·생활인구·카드매출', description: place.name, charts,
				notes: displayPanels.value.filter(panel => !panel.hasData).map(panel => panel.title + ' · ' + chartTabs[panel.key] + ' 집계 자료가 없습니다.') },
			{ title: '대상지별 주말 집중도 비교', description: targetCity + ' 관광지·상권',
				tables: [{ headers: ['대상지', '주말 방문자 매출(%)', '주말 생활인구(%)', '활력 유형', '총매출(억원)'],
					rows: comparisonRows.value.map(row => [row.name, formatNumber(row.x), formatNumber(row.y), row.vitalityType || '—', formatNumber(row.totalSalesEok)]) }] },
			{ title: '지표 정의와 자료', tables: [{ headers: ['지표', '산출 기준', '관측기간'],
				rows: metricCards.value.map(item => [item.label, item.description, item.period || '관측기간 미제공']) }],
				notes: ['자료 · ' + targetCity + ' 관광지·상권 데이터마트'] },
		],
	}
}

useAssistantContext('commerce', () => target.value && ({
 service: 'commerce', title: '관광지·상권 분석', route: '/visual/commerce', contextLabel: `${target.value.name} · ${target.value.region}`,
 dataMode: 'datamart', dataNote: '대상지별 원자료. CCTV는 관측지점별 통과 차량을 일별 합산하고 실제 관측일 수로 나눈 일평균이며, 생활인구·매출과 관측기간이 다릅니다. 생활인구는 기간 합계·시간대 평균을 구분하며, 월이 없는 업종·유형 집계에는 월 범위를 적용하지 않습니다. 주말 방문자 매출 비중은 원천 정의상 방문자 매출이 없으면 전체 매출 기준입니다.', suggestedQuestions: ['선택한 대상지의 생활인구와 매출을 설명해줘', '대상지별 주말 집중도를 비교해줘'],
 sections: [
  { id: 'tourism-target', label: '선택 대상지', scope: target.value.region, period: targetStats.value.periodLabel, note: `CCTV 관측기간: ${targetStats.value.cctvPeriodLabel}. 생활인구·외지인 매출 비중: ${targetStats.value.periodLabel}. 주말 방문자 매출 비중은 기준월 없는 유형 집계입니다.`, items: [{ label: '대상지', value: target.value.name }, { label: '유형', value: target.value.type === 'tourism' ? '관광지' : '상권' }, ...metricCards.value.map(item => ({ label: item.label, value: item.value ?? '집계 자료 없음', unit: item.unit }))] },
  ...chartContextSections.value,
  ...(comparisonRows.value.length ? [{ id: 'tourism-comparison', label: '대상지별 주말 집중도 비교', scope: `${targetCity} 대상지 ${targets.length}곳`, period: '관측기간 미제공', items: comparisonRows.value.map(row => ({ label: row.name, value: `주말 방문자 매출 ${formatNumber(row.x, 2)}% · 주말 생활인구 ${formatNumber(row.y, 2)}% · ${row.vitalityType || '활력 유형 미제공'} · 총매출 ${formatNumber(row.totalSalesEok, 2)}억원` })) }] : []),
 ],
}), () => tourismTargetSelection(target.value?.id, targets))
</script>

<style lang="scss">
.commerce-tourism {
 display: flex; flex-direction: column; gap: 14px;
 .tourism-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; padding: 12px 16px; }
 .control-label, .tourism-controls label { color: var(--dash-muted); font-size: 13px; margin: 0; }
 .tourism-controls select { max-width: 100%; border: 1px solid var(--dash-control-line); border-radius: 7px; background: var(--dash-panel-alt); color: var(--dash-text); padding: 7px 30px 7px 10px; font-size: var(--dash-font-body); line-height: 1.5; }
 .tourism-toggle, .tourism-chart-tabs { display: flex; flex-wrap: wrap; gap: 4px; }
 .tourism-toggle { padding: 3px; border: 1px solid var(--dash-control-line); border-radius: 8px; background: var(--dash-panel-alt); }
 .tourism-toggle button, .tourism-chart-tabs button { border: 0; border-radius: 5px; background: transparent; color: var(--dash-muted); font-size: var(--dash-font-body); padding: 6px 9px; font-weight: 500; }
 .tourism-toggle button.on, .tourism-chart-tabs button.on { background: var(--dash-blue); color: #fff; }
 .tourism-location { color: var(--dash-muted); font-size: 13px; }
 .tourism-reset { border: 1px solid var(--dash-control-line); border-radius: 7px; background: var(--dash-selected); color: var(--dash-control-text); padding: 7px 12px; font-size: var(--dash-font-body); font-weight: 500; }
 .tourism-controls > .tourism-reset { margin-left: auto; font-size: var(--dash-font-body); font-weight: 500; }
 .tourism-workspace { display: grid; grid-template-columns: minmax(0, 1fr) 470px; gap: 14px; align-items: start; }
 .tourism-map-card { min-width: 0; min-height: 0; display: flex; flex-direction: column; }
 .tourism-map-card .commerce-analysis-map { height: 640px; min-height: 300px; border-radius: 10px; }
 .tourism-map-card .card-hd { flex-wrap: wrap; gap: 6px; } .tourism-map-card .hd-left { flex-wrap: wrap; }
 .tourism-selection-message { margin: 8px 0 0; padding: 9px 12px; border: 1px solid var(--dash-control-line); border-radius: 6px; color: var(--dash-text); background: var(--dash-selected); font-size: 13px; }
 .tourism-chip { padding: 2px 8px; border: 1px solid var(--dash-cyan); border-radius: 12px; color: var(--dash-cyan); font-size: 13px; }
 .tourism-map-state { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; color: var(--dash-muted); font-size: 13px; }
 .tourism-map-key { display: flex; align-items: center; gap: 7px; left: 12px; bottom: 12px; padding: 8px 10px; border: 1px solid var(--dash-control-line); border-radius: 8px; background: var(--dash-panel-alt); font-size: 13px; color: var(--dash-text); } .tourism-map-key i { width: 10px; height: 10px; border-radius: 2px; } .tourism-map-key span { color: var(--dash-muted); font-size: 13px; }
 .tourism-analysis-panel { min-width: 0; display: flex; flex-direction: column; gap: 12px; max-height: 770px; overflow-y: auto; scrollbar-width: thin; padding-right: 4px; } .tourism-analysis-panel > * { flex-shrink: 0; }
 .tourism-kpis { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; } .tourism-kpis > div { min-width: 0; padding: 12px; background: var(--dash-panel-alt); border: 1px solid var(--dash-line); border-radius: 9px; } .tourism-kpis span { color: var(--dash-muted); font-size: var(--dash-font-body); display: block; line-height: 1.5; } .tourism-kpis strong { display: block; margin-top: 2px; color: var(--dash-text); font-size: 24px; font-weight: 700; line-height: 1.35; } .tourism-kpis small { margin-left: 4px; color: var(--dash-muted); font-size: 13px; }
 .tourism-empty { height: 190px; display: grid; place-items: center; text-align: center; color: var(--dash-muted); font-size: 13px; }
 .tourism-kpis .tourism-metric-period { display: block; margin: 4px 0 0; font-size: 12px; line-height: 1.5; }
 .tourism-chart { position: relative; height: 190px; margin-top: 8px; } .tourism-chart-panel .card-hd, .tourism-analysis-panel .card-hd { flex-wrap: wrap; gap: 6px; } .tourism-kpis strong { overflow-wrap: anywhere; } .tourism-load-error { color: var(--dash-muted); font-size: 13px; }
 .tourism-comparison-chart { position: relative; height: 300px; }
 .tourism-comparison .card-hd { flex-wrap: wrap; gap: 8px; } .tourism-comparison-empty { height: 300px; display: grid; place-items: center; color: var(--dash-muted); font-size: 13px; }
 .tourism-targets { display: flex; flex-wrap: wrap; justify-content: center; gap: 5px; margin-top: 12px; } .tourism-targets button { display: flex; align-items: center; gap: 5px; border: 1px solid transparent; border-radius: 6px; background: transparent; color: var(--dash-muted); font-size: var(--dash-font-body); padding: 4px 6px; line-height: 1.5; } .tourism-targets button.selected { color: var(--dash-text); border-color: var(--dash-cyan); background: var(--dash-selected); } .tourism-targets i { width: 7px; height: 7px; border-radius: 50%; }
 .tourism-facilities { margin-top: 10px; font-size: var(--dash-font-body); color: var(--dash-muted); } .tourism-facilities summary { cursor: pointer; padding: 5px 0; } .tourism-facilities input { width: 100%; border: 1px solid var(--dash-control-line); border-radius: 6px; background: var(--dash-panel-alt); color: var(--dash-text); padding: 7px 9px; } .tourism-facility-results { max-height: 110px; overflow-y: auto; } .tourism-facility-results button { display: flex; justify-content: space-between; gap: 6px; width: 100%; border: 0; border-bottom: 1px solid var(--dash-line); padding: 9px 6px; background: transparent; color: var(--dash-control-text); font-size: var(--dash-font-body); text-align: left; flex-wrap: wrap; line-height: 1.5; } .tourism-facility-results button[aria-pressed='true'] { background: var(--dash-selected); color: var(--dash-cyan); } .tourism-facility-results small { color: var(--dash-muted); font-size: 13px; }
}
@media (max-width: 1300px) { .commerce-tourism .tourism-workspace { grid-template-columns: minmax(0, 1fr) 410px; } }
@media (max-width: 1100px) { .commerce-tourism { .tourism-workspace { grid-template-columns: 1fr; height: auto; } .tourism-map-card { min-height: 530px; } .tourism-map-card .commerce-analysis-map { height: 470px; } .tourism-analysis-panel { max-height: none; overflow: visible; padding-right: 0; } } }
@media (max-width: 600px) { .commerce-tourism { .tourism-controls { gap: 8px; } .tourism-location { flex-basis: 70%; } .tourism-map-card { min-height: 560px; } .tourism-kpis { gap: 6px; } .tourism-comparison-empty, .tourism-comparison-chart { height: 230px; } } }
@media (min-width: 1280px) { .assistant-docked .commerce-tourism .tourism-workspace { grid-template-columns: minmax(0, 1fr) clamp(340px, 27vw, 390px); } }
</style>
