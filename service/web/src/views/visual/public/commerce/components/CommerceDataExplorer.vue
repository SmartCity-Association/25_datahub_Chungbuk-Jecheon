<template>
  <section class="commerce-data-explorer">
    <div class="card-hd">
      <div class="hd-left">
        <h3>상권 데이터 탐색</h3>
        <span class="explorer-location">{{ scopeName }}</span>
      </div>
      <span class="hd-unit">{{ periodLabel }}</span>
    </div>
    <div
      class="explorer-tabs"
      role="tablist"
      aria-label="상권 데이터 탐색"
    >
      <button
        v-for="(tab, index) in EXPLORER_TABS"
        :id="`${uid}-${tab.key}-tab`"
        :key="tab.key"
        type="button"
        role="tab"
        :class="{ on: activeTab === tab.key }"
        :aria-selected="activeTab === tab.key"
        :aria-controls="`${uid}-panel`"
        :tabindex="activeTab === tab.key ? 0 : -1"
        @click="activeTab = tab.key"
        @keydown="moveTab($event, index)"
      >
        {{ tab.label }}
      </button>
    </div>
    <div
      :id="`${uid}-panel`"
      role="tabpanel"
      :aria-labelledby="`${uid}-${activeTab}-tab`"
      :aria-busy="loading"
    >
      <p
        v-if="loading"
        class="explorer-state"
        role="status"
      >
        데이터를 불러오는 중입니다…
      </p>
      <div
        v-else-if="error"
        class="explorer-state"
        role="alert"
      >
        {{ error }}
        <button
          type="button"
          @click="loadRows"
        >
          다시 불러오기
        </button>
      </div>
      <template v-else>
        <div class="explorer-kpis">
          <div
            v-for="item in current.kpis"
            :key="item.label"
            class="explorer-kpi"
          >
            <div class="explorer-kpi-label">
              <span>{{ item.label }}</span>
              <span :class="['explorer-source', isPublic ? 'public' : 'private']">{{ isPublic ? '공공' : '민간' }}</span>
              <details class="explorer-info">
                <summary :aria-label="`${item.label} 산출 방법`">
                  ⓘ
                </summary>
                <p>{{ item.info }}</p>
              </details>
            </div>
            <strong>{{ item.value }}<small v-if="item.unit && item.value !== '—'">{{ item.unit }}</small></strong>
          </div>
        </div>
        <div class="explorer-charts">
          <div
            v-for="panel in displayPanels"
            :key="`${activeTab}-${panel.id}`"
            class="explorer-chart-panel"
          >
            <div class="explorer-chart-head">
              <h4>{{ panel.displayTitle }}</h4>
              <details class="explorer-info">
                <summary :aria-label="`${panel.displayTitle} 산출 방법`">
                  ⓘ
                </summary>
                <p>{{ panel.info }}</p>
              </details>
              <span>{{ panel.displayUnit }}</span>
            </div>
            <div
              v-if="panel.tabs.length"
              class="explorer-subtabs"
              role="group"
              :aria-label="`${panel.title} 보기 전환`"
            >
              <button
                v-for="tab in panel.tabs"
                :key="tab.key"
                type="button"
                :class="{ on: panel.activeKey === tab.key }"
                :aria-pressed="panel.activeKey === tab.key"
                @click="variants[panel.id] = tab.key"
              >
                {{ tab.label }}
              </button>
            </div>
            <div
              v-else-if="panel.chart.reference"
              class="explorer-reference"
            >
              <span><i />{{ areaProfile.shortName }} 평균 1.0</span>
              <span v-if="cityName"><b>◆</b>{{ cityName }} 평균</span>
            </div>
            <div
              v-else
              class="explorer-subtabs-spacer"
            />
            <div
              class="explorer-chart"
              role="img"
              :aria-label="`${scopeName} ${panel.displayTitle} (${panel.displayUnit})`"
            >
              <Bar
                v-if="hasData(panel.chart) && panel.chart.type === 'bar'"
                :key="`${activeTab}-${panel.id}-${panel.activeKey}`"
                :data="panel.chart.data"
                :options="panel.chart.options"
                :plugins="panel.plugins"
              />
              <Line
                v-else-if="hasData(panel.chart) && panel.chart.type === 'line'"
                :key="`${activeTab}-${panel.id}-${panel.activeKey}`"
                :data="panel.chart.data"
                :options="panel.chart.options"
              />
              <p
                v-else
                class="explorer-empty"
              >
                조회 결과가 없습니다.
              </p>
            </div>
          </div>
        </div>
      </template>
    </div>
  </section>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { ref, shallowRef, computed, watch, onBeforeUnmount, getCurrentInstance } from 'vue'
import { Bar, Line } from 'vue-chartjs'
import { Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, BarElement, Tooltip, Legend, Filler } from 'chart.js'
import { requestCommerceData, distributionRowsForPeriod, scopeRegions, distributionSeries, formatPeriod, formatNumber } from '@/utils/commerceDatamart.mjs'
import { EXPLORER_TABS, buildCommerceExplorer } from '@/utils/commerceExplorer.mjs'
import { commerceReportChart } from '../report.mjs'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Tooltip, Legend, Filler)
const props = defineProps({
	bundle: { type: Object, required: true },
	scope: { type: String, default: 'ALL' },
	dong: { type: String, default: null },
	scopeName: { type: String, default: `${areaProfile.shortName} 전체` },
})
const uid = `commerce-explorer-${getCurrentInstance().uid}`
const activeTab = ref('card'), variants = ref({})
const rows = shallowRef([]), provincialRows = shallowRef([]), cityRows = shallowRef([])
const loading = ref(true), error = ref('')
const selectedRegions = computed(() => scopeRegions(props.bundle.regions, props.scope, props.dong))
const selectedCodes = computed(() => new Set(selectedRegions.value.map(row => row.code)))
const industries = computed(() => props.bundle.industries.filter(row => selectedCodes.value.has(String(row.mois_dong_cd))))
const cityCode = computed(() => props.dong ? selectedRegions.value[0]?.sgg_cd : null)
const cityName = computed(() => props.dong ? selectedRegions.value[0]?.sgg : '')
const cityCount = computed(() => cityCode.value ? props.bundle.regions.filter(row => row.sgg_cd === cityCode.value).length : 0)
const originNames = computed(() => Object.fromEntries(props.bundle.regions.map(row => [row.sgg_cd, row.sgg])))
const data = computed(() => buildCommerceExplorer({ rows: rows.value, regions: selectedRegions.value, industries: industries.value, period: props.bundle.meta.period, provincialRows: provincialRows.value, provinceCount: props.bundle.regions.length, cityRows: cityRows.value, cityCount: cityCount.value, originNames: originNames.value }))
const current = computed(() => data.value[activeTab.value])
const isPublic = computed(() => ['stores', 'residents'].includes(activeTab.value))
const periodLabel = computed(() => {
	const months = distributionSeries(rows.value, 'card_month').map(item => item.code).filter(code => /^\d{6}$/.test(code)).sort()
	return months.length ? `${months[0].slice(0, 4)}.${months[0].slice(4)}~${months.at(-1).slice(0, 4)}.${months.at(-1).slice(4)}` : formatPeriod(props.bundle.meta.period)
})

let controller
async function loadRows() {
	controller?.abort()
	const currentRequest = new AbortController(); controller = currentRequest
	const period = props.bundle.meta.period
	const dong = props.dong, sigun = !dong && props.scope !== 'ALL' ? props.scope : null
	const city = cityCode.value
	rows.value = []; provincialRows.value = []; cityRows.value = []; loading.value = true; error.value = ''
	const fetchRows = params => requestCommerceData('commerce/distributions', { signal: currentRequest.signal, params: { aggregate: true, period, ...params } }).then(payload => distributionRowsForPeriod(payload, period))
	try {
		const selected = fetchRows({ dong, sigun })
		const province = dong || sigun ? fetchRows({}) : selected
		const cityResult = city ? fetchRows({ sigun: city }) : Promise.resolve([])
		const [selectedData, provinceData, cityData] = await Promise.all([selected, province, cityResult])
		if (!currentRequest.signal.aborted) { rows.value = selectedData; provincialRows.value = provinceData; cityRows.value = cityData }
	} catch (cause) {
		if (!currentRequest.signal.aborted) error.value = cause.message || '데이터를 불러오지 못했습니다.'
	} finally {
		if (!currentRequest.signal.aborted) loading.value = false
	}
}
watch(() => [props.scope, props.dong, props.bundle], loadRows, { immediate: true })
watch(activeTab, () => { variants.value = {} })
onBeforeUnmount(() => controller?.abort())
function moveTab(event, index) {
	const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End']
	if (!keys.includes(event.key)) return
	event.preventDefault()
	const next = event.key === 'Home' ? 0 : event.key === 'End' ? EXPLORER_TABS.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + EXPLORER_TABS.length) % EXPLORER_TABS.length
	activeTab.value = EXPLORER_TABS[next].key
	event.currentTarget.parentElement.querySelectorAll('button')[next]?.focus()
}
function hasData(chart) { return chart.data.datasets.some(dataset => dataset.data.some(Number.isFinite)) }
const BASE_OPTIONS = {
	responsive: true, maintainAspectRatio: false,
	plugins: { legend: { position: 'bottom', labels: { color: '#8ea6bf', boxWidth: 10, font: { size: 13 } } }, tooltip: { titleFont: { size: 13 }, bodyFont: { size: 13 } } },
	scales: { x: { grid: { color: '#12304c' }, ticks: { color: '#8ea6bf', maxRotation: 50, font: { size: 13 } } }, y: { beginAtZero: true, grid: { color: '#12304c' }, ticks: { color: '#8ea6bf', font: { size: 13 } } } },
}
function optionsFor(chart, unit) {
	const options = chart.options || {}
	const suffix = unit.replace(/^단위:\s*/, '')
	const digits = chart.displayDigits ?? (['개', '명', '대', '건', '가구', '원', '곳'].includes(suffix) ? 0 : 2)
	const valueAxis = options.indexAxis === 'y' ? 'x' : 'y'
	const scales = Object.fromEntries(['x', 'y'].map(axis => [axis, { ...BASE_OPTIONS.scales[axis], ...options.scales?.[axis], ticks: { ...BASE_OPTIONS.scales[axis].ticks, ...options.scales?.[axis]?.ticks } }]))
	scales[valueAxis].ticks = { callback: value => formatNumber(value, digits), ...scales[valueAxis].ticks, ...(digits === 0 ? { precision: 0 } : {}) }
	const tooltip = {
		...BASE_OPTIONS.plugins.tooltip, ...options.plugins?.tooltip,
		callbacks: {
			label: context => `${context.dataset.label}: ${formatNumber(context.parsed[valueAxis], digits)}${suffix.includes('=') ? ' 지수' : ` ${suffix}`}`,
			...options.plugins?.tooltip?.callbacks,
		},
	}
	return { ...BASE_OPTIONS, ...options, scales, layout: { padding: { top: chart.reference ? 22 : 2 } }, plugins: { ...BASE_OPTIONS.plugins, ...options.plugins, tooltip, legend: { ...BASE_OPTIONS.plugins.legend, ...options.plugins?.legend } } }
}
function facilityMarkers(chart) {
	if (!chart.reference) return []
	return [{ id: 'facilityComparison', afterDatasetsDraw(instance) {
		const { ctx, chartArea, scales: { x, y } } = instance
		if (!x || !y || !chartArea) return
		const px = x.getPixelForValue(1)
		ctx.save(); ctx.strokeStyle = '#f87171'; ctx.lineWidth = 1.5; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(px, chartArea.top); ctx.lineTo(px, chartArea.bottom); ctx.stroke(); ctx.setLineDash([])
		ctx.fillStyle = '#fca5a5'; ctx.font = '700 13px sans-serif'
		const label = `${areaProfile.shortName} 평균 ${formatNumber(1)}`
		ctx.textAlign = px + ctx.measureText(label).width + 3 > chartArea.right ? 'right' : 'left'
		ctx.fillText(label, px + (ctx.textAlign === 'right' ? -3 : 3), chartArea.top - 5)
		chart.comparison.forEach((value, index) => {
			if (!Number.isFinite(value)) return
			const dx = x.getPixelForValue(value), dy = y.getPixelForValue(index)
			ctx.beginPath(); ctx.moveTo(dx, dy - 4); ctx.lineTo(dx + 4, dy); ctx.lineTo(dx, dy + 4); ctx.lineTo(dx - 4, dy); ctx.closePath(); ctx.fillStyle = '#fde047'; ctx.fill()
		})
		ctx.restore()
	} }]
}
const displayPanels = computed(() => current.value.panels.map(panel => {
	const activeKey = panel.tabs.some(tab => tab.key === variants.value[panel.id]) ? variants.value[panel.id] : panel.tabs[0]?.key || 'main'
	const choice = panel.tabs.find(tab => tab.key === activeKey)
	const chart = panel.charts[activeKey]
	const displayUnit = choice?.unit || panel.unit
	return { ...panel, activeKey, displayTitle: choice?.title || panel.title, displayUnit, plugins: facilityMarkers(chart), chart: { ...chart, options: optionsFor(chart, displayUnit) } }
}))
function reportSection() {
	if (loading.value) throw new Error('선택 지역의 상권 통계를 불러오는 중입니다. 잠시 후 다시 시도해 주세요.')
	if (error.value) throw new Error('상권 데이터 탐색에서 자료를 다시 불러온 뒤 출력해 주세요.')
	const tabLabel = EXPLORER_TABS.find(tab => tab.key === activeTab.value).label
	const charts = displayPanels.value.filter(panel => hasData(panel.chart)).map(panel => {
		const variant = panel.tabs.find(tab => tab.key === panel.activeKey)
		const title = [panel.displayTitle, variant?.label].filter(Boolean).join(' · ')
		const chart = commerceReportChart(title, panel.chart.data, panel.displayUnit.replace(/^단위:\s*/, ''), panel.chart.type)
		if (panel.id === 'pyramid') {
			for (const series of chart.series) series.values = series.values.map(value => value === null ? null : Math.abs(value))
		}
		if (panel.chart.reference) {
			chart.series.push({ name: areaProfile.shortName + ' 평균', values: chart.labels.map(() => panel.chart.reference) })
			if (cityName.value) chart.series.push({ name: cityName.value + ' 평균', values: panel.chart.comparison })
		}
		return chart
	})
	for (const source of ['card', 'living', 'stores']) {
		if (source === activeTab.value) continue
		const trend = data.value[source].panels[0]
		const chart = trend.charts.main
		if (hasData(chart)) charts.push(commerceReportChart(trend.title, chart.data, trend.unit.replace(/^단위:\s*/, ''), chart.type))
	}
	return {
		title: '상권 데이터 탐색 · ' + tabLabel, description: props.scopeName + ' · ' + periodLabel.value,
		metrics: current.value.kpis.map(item => ({ label: item.label, value: item.value === '—' ? '—' : String(item.value) + item.unit })),
		charts,
	}
}
defineExpose({ reportSection })
</script>

<style lang="scss" scoped>
.commerce-data-explorer {
	min-width: 0;
	.card-hd { gap: 12px; flex-wrap: wrap; }
	.hd-left { flex-wrap: wrap; }
	.explorer-location { color: var(--dash-cyan); background: var(--dash-selected); border: 1px solid var(--dash-control-line); border-radius: 12px; padding: 2px 8px; font-size: 13px; }
	.explorer-tabs { display: flex; flex-wrap: wrap; gap: 6px; }
	.explorer-tabs button, .explorer-subtabs button, .explorer-state button { border: 1px solid var(--dash-control-line); background: var(--dash-panel-alt); color: var(--dash-control-text); border-radius: 8px; padding: 6px 14px; font-size: var(--dash-font-body); font-weight: 500; cursor: pointer; line-height: 1.5; }
	button.on { background: var(--dash-blue); border-color: var(--dash-blue); color: #fff; }
	button:focus-visible, summary:focus-visible { outline: 2px solid var(--dash-cyan); outline-offset: 3px; }
	.explorer-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 10px 0; }
	.explorer-kpi { min-width: 0; background: var(--dash-panel-alt); border: 1px solid var(--dash-line); border-radius: 9px; padding: 12px; }
	.explorer-kpi-label { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; color: var(--dash-muted); font-size: var(--dash-font-body); }
	.explorer-kpi strong { display: block; margin-top: 2px; font-size: 24px; font-weight: 700; color: var(--dash-text); overflow-wrap: anywhere; line-height: 1.35; }
	.explorer-kpi strong small { font-size: 13px; margin-left: 4px; font-weight: 500; color: var(--dash-muted); }
	.explorer-source { padding: 1px 5px; font-size: 13px; font-weight: 500; border-radius: 9px; white-space: nowrap; }
	.explorer-source.public { background: #0e3a2a; color: #6ee7b7; border: 1px solid #166534; }
	.explorer-source.private { background: #3b1d0b; color: #fdba74; border: 1px solid #9a3412; }
	.explorer-info { position: relative; display: inline-block; color: var(--dash-cyan); font-size: 13px; }
	.explorer-info summary { cursor: pointer; list-style: none; padding: 0 2px; }
	.explorer-info summary::-webkit-details-marker { display: none; }
	.explorer-info p { position: absolute; z-index: 6; top: 22px; right: -6px; width: 220px; max-width: 72vw; padding: 10px 12px; border: 1px solid var(--dash-control-line); border-radius: 8px; background: var(--dash-panel-alt); color: var(--dash-control-text); box-shadow: 0 5px 16px #0004; font-size: 13px; line-height: 1.6; font-weight: 400; }
	.explorer-charts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 18px; }
	.explorer-chart-panel { min-width: 0; }
	.explorer-chart-head { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; min-height: 20px; margin-bottom: 6px; }
	.explorer-chart-head h4 { color: var(--dash-text); font-size: var(--dash-font-section); font-weight: 600; margin: 0; line-height: 1.5; }
	.explorer-chart-head > span { margin-left: auto; font-size: 13px; color: var(--dash-muted); }
	.explorer-subtabs { display: flex; gap: 4px; min-height: 32px; margin-bottom: 6px; flex-wrap: wrap; }
	.explorer-subtabs button { padding: 3px 9px; border-radius: 6px; font-size: var(--dash-font-body); font-weight: 500; }
	.explorer-subtabs-spacer { height: 33px; }
	.explorer-reference { display: flex; align-items: center; gap: 12px; min-height: 27px; margin-bottom: 6px; font-size: 13px; color: var(--dash-muted); }
	.explorer-reference span { display: inline-flex; align-items: center; gap: 4px; }
	.explorer-reference i { width: 18px; border-top: 2px dashed #f87171; }
	.explorer-reference b { color: #fde047; }
	.explorer-chart { position: relative; height: 220px; }
	.explorer-empty, .explorer-state { color: var(--dash-muted); padding: 32px 10px; font-size: 13px; text-align: center; }
	.explorer-empty { padding-top: 80px; }
	.explorer-state button { margin-left: 10px; }
	@media (max-width: 1100px) { .explorer-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } .explorer-charts { grid-template-columns: 1fr; gap: 22px; } }
	@media (max-width: 550px) { .explorer-tabs { gap: 5px; } .explorer-tabs button { flex: 1 1 42%; } .explorer-kpi strong { font-size: 24px; font-weight: 700; line-height: 1.35; } }
}
</style>
