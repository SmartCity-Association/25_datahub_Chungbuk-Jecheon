<template>
  <div class="trend-panel">
    <div class="tp-head">
      <span class="tp-title">| {{ title }}</span>
      <span
        v-if="unit"
        class="tp-unit"
      >{{ unit }}</span>
    </div>
    <div
      class="tp-tabs"
      role="group"
      :aria-label="`${title} 보기 전환`"
    >
      <button
        v-for="t in tabs"
        :key="t.key"
        type="button"
        :class="{ on: tab === t.key }"
        :aria-pressed="tab === t.key"
        :aria-controls="chartId"
        @click="tab = t.key"
      >
        {{ t.label }}
      </button>
    </div>
    <div
      :id="chartId"
      class="tp-chart"
      :style="{ height }"
      role="img"
      aria-live="polite"
      :aria-label="chartAria"
    >
      <Bar
        v-if="hasData && current.type === 'bar'"
        :data="current.data"
        :options="current.options"
      />
      <Line
        v-else-if="hasData && current.type === 'line'"
        :data="current.data"
        :options="current.options"
      />
      <p
        v-else
        class="tp-empty"
      >
        선택 범위의 자료가 제공되지 않았습니다.
      </p>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, getCurrentInstance } from 'vue'
import { Bar, Line } from 'vue-chartjs'
import {
	Chart as ChartJS, CategoryScale, LinearScale, PointElement, LineElement, BarElement, Tooltip, Legend, Filler,
} from 'chart.js'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, BarElement, Tooltip, Legend, Filler)

const props = defineProps({
	title: { type: String, required: true },
	unit: { type: String, default: '' },
	// [{ key, label }]
	tabs: { type: Array, required: true },
	// { [tabKey]: { type: 'bar'|'line', data: chartjsData, options?: chartjsOptions } }
	charts: { type: Object, required: true },
	height: { type: String, default: '220px' },
})

const tab = ref(props.tabs[0]?.key)
watch(() => props.tabs, (list) => {
	if (!list.some(t => t.key === tab.value)) tab.value = list[0]?.key
})

// 차트 영역 식별자 + 스크린리더용 요약 (탭 전환 시 aria-live로 통지)
const chartId = `tp-chart-${getCurrentInstance().uid}`
const hasData = computed(() => props.charts[tab.value]?.data?.datasets?.some(dataset => dataset.data?.some(value => value !== null && Number.isFinite(value))))
const chartAria = computed(() => {
	const label = props.tabs.find(t => t.key === tab.value)?.label || ''
	const d = props.charts[tab.value]?.data
	if (!d) return `${props.title} ${label} 차트`
	const summary = (d.datasets || [])
		.filter(ds => ds.label)
		.map(ds => {
			const vals = (ds.data || []).filter(v => v != null)
			const last = vals[vals.length - 1]
			return `${ds.label} 최근 ${last ?? '-'}`
		}).join(', ')
	return `${props.title} ${label} 차트${props.unit ? ` (${props.unit})` : ''}${summary ? '. ' + summary : ''}`
})

const BASE_OPTIONS = {
	responsive: true,
	maintainAspectRatio: false,
	scales: {
		y: { ticks: { color: '#8baec5', font: { size: 13 } }, grid: { color: 'rgba(113,179,216,.13)' } },
		x: { ticks: { color: '#8baec5', font: { size: 13 }, maxRotation: 45 }, grid: { display: false } },
	},
	plugins: { legend: { position: 'bottom', labels: { color: '#9fbed2', boxWidth: 10, font: { size: 13 } } }, tooltip: { titleFont: { size: 13 }, bodyFont: { size: 13 } } },
}

const current = computed(() => {
	const c = props.charts[tab.value] || { type: 'bar', data: { labels: [], datasets: [] } }
	return {
		type: c.type || 'bar',
		data: c.data,
		options: {
			...BASE_OPTIONS,
			...(c.options || {}),
			scales: {
				x: { ...BASE_OPTIONS.scales.x, ...(c.options?.scales?.x || {}) },
				y: { ...BASE_OPTIONS.scales.y, ...(c.options?.scales?.y || {}) },
			},
			plugins: {
				...BASE_OPTIONS.plugins,
				...(c.options?.plugins || {}),
				legend: { ...BASE_OPTIONS.plugins.legend, ...(c.options?.plugins?.legend || {}) },
			},
		},
	}
})
</script>

<style lang="scss">
.commerce-page .trend-panel {
	min-width: 0;
	.tp-empty { padding: 60px 12px; text-align: center; color: var(--dash-muted); font-size: 13px; }
	.tp-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		flex-wrap: wrap;
		gap: 6px 12px;
		margin-bottom: 8px;
	}
	.tp-title { font-size: var(--dash-font-section); font-weight: 600; line-height: 1.5; color: var(--font_main); }
	.tp-unit { font-size: 13px; color: var(--font_placeholder); }
	.tp-tabs {
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		margin-bottom: 10px;
		button {
			border: 1px solid var(--border1);
			background: var(--dash-selected);
			border-radius: 7px;
			font-size: var(--dash-font-body);
			font-weight: 500;
			line-height: 1.5;
			color: var(--font_sub);
			padding: 4px 10px;
			cursor: pointer;
			&.on { background: var(--dash-blue); border-color: var(--dash-control-line); color: #fff; }
		}
	}
}
</style>
