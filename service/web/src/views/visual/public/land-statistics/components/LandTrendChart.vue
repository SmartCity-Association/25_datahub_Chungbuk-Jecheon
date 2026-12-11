<template>
  <section
    ref="host"
    class="land-trend"
    aria-label="선택 지역 추이"
  >
    <ul
      v-if="rows.length"
      class="land-trend__legend"
      aria-label="추이 지역 범례"
    >
      <li
        v-for="row in rows"
        :key="row.id"
      >
        <span
          class="land-trend__swatch"
          :class="{ 'land-trend__swatch--dashed': row.dashed }"
          :style="{ backgroundColor: row.dashed ? 'transparent' : row.color, borderColor: row.color }"
          aria-hidden="true"
        />
        <span>{{ row.label }}</span>
      </li>
    </ul>
    <p class="land-trend__unit">
      {{ indexed ? '지수 · 시작=100' : `단위: ${unit || '단위 미제공'}` }}
    </p>
    <svg
      v-if="hasValues"
      class="land-trend__chart"
      :viewBox="`0 0 ${width} ${HEIGHT}`"
      role="img"
      :aria-labelledby="`${chartId}-title ${chartId}-description`"
    >
      <title :id="`${chartId}-title`">{{ indexed ? '시작=100으로 비교한 지역 추이' : '선택 지역의 시점별 추이' }}</title>
      <desc :id="`${chartId}-description`">{{ chartDescription }} 보안처리 또는 미적재 구간은 연결하지 않습니다. 아래 추이값 표에서 모든 시점의 값을 확인할 수 있습니다.</desc>
      <g
        v-for="tick in axis.ticks"
        :key="tick"
        class="land-trend__tick"
      >
        <line
          :x1="LEFT"
          :x2="width - RIGHT"
          :y1="y(tick)"
          :y2="y(tick)"
        />
        <text
          :x="LEFT - 8"
          :y="y(tick) + 4"
          text-anchor="end"
        >{{ axisNumber(tick) }}</text>
      </g>
      <line
        v-if="indexed && axis.min <= 100 && axis.max >= 100"
        class="land-trend__baseline"
        :x1="LEFT"
        :x2="width - RIGHT"
        :y1="y(100)"
        :y2="y(100)"
      />
      <line
        class="land-trend__axis"
        :x1="LEFT"
        :x2="width - RIGHT"
        :y1="BOTTOM_Y"
        :y2="BOTTOM_Y"
      />
      <g
        v-for="tick in periodTicks"
        :key="tick.index"
        class="land-trend__period"
      >
        <line
          :x1="x(tick.index)"
          :x2="x(tick.index)"
          :y1="BOTTOM_Y"
          :y2="BOTTOM_Y + 5"
        />
        <text
          :x="x(tick.index)"
          :y="BOTTOM_Y + 22"
          :text-anchor="tick.anchor"
        >{{ tick.label }}</text>
      </g>
      <g
        v-for="row in plottedRows"
        :key="row.id"
        :aria-label="row.label"
      >
        <path
          v-for="(segment, index) in row.segments"
          :key="`${row.id}-${index}`"
          :d="segment"
          :stroke="row.color"
          :stroke-dasharray="row.dashed ? '6 4' : undefined"
          class="land-trend__line"
        />
        <circle
          v-for="point in row.visiblePoints"
          :key="point.period"
          :cx="point.x"
          :cy="point.y"
          :fill="row.color"
          r="3.5"
          class="land-trend__point"
        >
          <title>{{ row.label }} · {{ point.period }} · {{ formatNumber(point.value) }}{{ indexed ? ' 지수' : ` ${unit}` }}</title>
        </circle>
      </g>
    </svg>
    <p
      v-else
      class="land-trend__empty"
      role="status"
    >
      {{ rows.length ? '선택한 기간에 표시할 추이 값이 없습니다.' : '추이를 표시할 항목을 선택해 주세요.' }}
      <span v-if="indexed">시작값이 없거나 0이면 지수를 계산할 수 없습니다.</span>
    </p>
    <p class="land-trend__note">
      {{ timeline.length === 1 ? '단일 시점 자료는 점으로 표시합니다.' : '보안처리·미적재 구간은 선을 연결하지 않습니다.' }}
    </p>
    <details class="land-trend__values">
      <summary>추이값 표 보기</summary>
      <p
        v-if="indexed"
        class="land-trend__table-note"
      >
        지수 모드에서는 시작=100으로 환산한 값을 표시합니다.
      </p>
      <div
        class="land-trend__table-wrap"
        tabindex="0"
        aria-label="기간별 지역 추이값 표"
      >
        <table>
          <caption>{{ indexed ? '시작=100 지수의 기간별 지역 비교' : `기간별 지역 원천값 (${unit || '단위 미제공'})` }}</caption>
          <thead>
            <tr>
              <th scope="col">
                기간
              </th>
              <th
                v-for="row in rows"
                :key="row.id"
                scope="col"
              >
                {{ row.label }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(period, index) in timeline"
              :key="period"
            >
              <th scope="row">
                {{ period }}
              </th>
              <td
                v-for="row in rows"
                :key="row.id"
              >
                {{ pointText(row.points[index]) }}
              </td>
            </tr>
            <tr v-if="!timeline.length">
              <td :colspan="rows.length + 1">
                선택된 시점이 없습니다.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, useId } from 'vue'
import { formatDisplayNumber, formatMetricNumber } from '@/utils/displayNumber.mjs'

const props = defineProps({
  series: { type: Array, default: () => [] },
  periods: { type: Array, default: () => [] },
  unit: { type: String, default: '' },
  indexed: { type: Boolean, default: false },
  average: { type: Boolean, default: false },
})
const HEIGHT = 246, LEFT = 64, RIGHT = 16, TOP = 16, BOTTOM_Y = 204
const COLORS = ['#67d9ff', '#ffcf78', '#d9a0ff', '#77e2ba', '#ff9fbc', '#b8cbff']
const host = ref(null), width = ref(420)
const chartId = `land-trend-${useId()}`
let observer = null

// The parent supplies the selected source periods and optional index conversion.
// A missing period is represented as a gap; this component never interpolates it.
const timeline = computed(() => [...new Set(props.periods.filter(period => typeof period === 'string' && period.length))])
function valid(point) {
  return point && (point.status === undefined || point.status === 'ok') && typeof point.value === 'number' && Number.isFinite(point.value)
}
function periodLookup(points) {
  const values = new Map()
  for (const point of Array.isArray(points) ? points : []) {
    if (!point || typeof point.period !== 'string') continue
    const previous = values.get(point.period)
    if (point.status === 'suppressed' || previous?.status === 'suppressed') values.set(point.period, { period: point.period, status: 'suppressed', value: null })
    else if (previous && (previous.status !== point.status || previous.value !== point.value)) values.set(point.period, { period: point.period, status: 'missing', value: null })
    else values.set(point.period, point)
  }
  return values
}
const rows = computed(() => props.series.map((series, index) => {
  const points = periodLookup(series?.points)
  return {
    id: String(series?.id ?? index),
    label: String(series?.label || `지역 ${index + 1}`),
    dashed: series?.dashed === true,
    color: typeof series?.color === 'string' && /^#[0-9a-f]{3,8}$/i.test(series.color) ? series.color : COLORS[index % COLORS.length],
    points: timeline.value.map(period => points.get(period) || { period, value: null, status: 'missing' }),
  }
}))
const values = computed(() => rows.value.flatMap(row => row.points.filter(valid).map(point => point.value)))
const hasValues = computed(() => values.value.length > 0)
const wholeNumberScale = computed(() => !props.indexed && !props.average && ['명', '동', '개', '년', '코드', '(분류값)'].includes(props.unit))
const chartDescription = computed(() => `${rows.value.map(row => row.label).join(', ')}. ${timeline.value[0] || ''}부터 ${timeline.value.at(-1) || ''}까지. ${props.indexed ? '시작=100 지수' : `단위 ${props.unit || '미제공'}`}.`)

function niceStep(value) {
  const power = 10 ** Math.floor(Math.log10(value)), fraction = value / power
  return (fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10) * power
}
const axis = computed(() => {
  if (!hasValues.value) return { min: 0, max: 1, ticks: [0, .5, 1] }
  let low = Math.min(...values.value), high = Math.max(...values.value)
  if (!props.indexed) { low = Math.min(0, low); high = Math.max(0, high) }
  if (low === high) {
    const padding = Math.abs(low) * .05 || 1
    low = props.indexed || low < 0 ? low - padding : 0
    high += padding
  }
  const step = Math.max(wholeNumberScale.value ? 1 : 0, niceStep((high - low) / 4))
  const min = Math.floor(low / step) * step, max = Math.ceil(high / step) * step
  const count = Math.max(1, Math.min(10, Math.round((max - min) / step)))
  return { min, max, ticks: Array.from({ length: count + 1 }, (_, index) => Number((min + step * index).toPrecision(12))) }
})
function x(index) {
  const available = Math.max(1, width.value - LEFT - RIGHT)
  return timeline.value.length <= 1 ? LEFT + available / 2 : LEFT + index / (timeline.value.length - 1) * available
}
function y(value) { return TOP + (axis.value.max - value) / (axis.value.max - axis.value.min) * (BOTTOM_Y - TOP) }
const periodTicks = computed(() => {
  const length = timeline.value.length
  if (!length) return []
  const count = Math.min(length, Math.max(2, Math.floor((width.value - LEFT - RIGHT) / 65) + 1))
  const indices = length === 1 ? [0] : [...new Set(Array.from({ length: count }, (_, index) => Math.round(index * (length - 1) / (count - 1))))]
  return indices.map(index => ({
    index,
    label: width.value < 460 && /^\d{4}\.\d{2}$/.test(timeline.value[index]) ? timeline.value[index].slice(2) : timeline.value[index],
    anchor: length === 1 ? 'middle' : index === 0 ? 'start' : index === length - 1 ? 'end' : 'middle',
  }))
})
const plottedRows = computed(() => rows.value.map(row => {
  const segments = [], visiblePoints = []
  let run = []
  const flush = () => { if (run.length > 1) segments.push(run.map((point, index) => `${index ? 'L' : 'M'} ${point.x} ${point.y}`).join(' ')); run = [] }
  row.points.forEach((point, index) => {
    if (!valid(point)) { flush(); return }
    const plotted = { ...point, x: x(index), y: y(point.value) }
    visiblePoints.push(plotted); run.push(plotted)
  })
  flush()
  return { ...row, segments, visiblePoints }
}))
function formatNumber(value) {
  return formatMetricNumber(value, props.unit, { indexed: props.indexed, average: props.average, ...(['코드', '(분류값)'].includes(props.unit) && !props.indexed ? { digits: 0 } : {}) })
}
function axisNumber(value) {
  const magnitude = Math.abs(value)
  if (magnitude >= 1e8) return `${formatDisplayNumber(value / 1e8)}억`
  if (magnitude >= 1e4) return `${formatDisplayNumber(value / 1e4)}만`
  return formatNumber(value)
}
function pointText(point) {
  if (point?.status === 'suppressed') return '보안처리'
  if (valid(point)) return formatNumber(point.value)
  if (props.indexed && (point?.status === 'ok' || point?.status === undefined)) return '지수 산출 불가'
  return '미적재'
}
function resize() { if (host.value) width.value = Math.max(1, host.value.getBoundingClientRect().width) }
onMounted(() => {
  resize()
  if (typeof ResizeObserver !== 'undefined') { observer = new ResizeObserver(resize); observer.observe(host.value) }
  else window.addEventListener('resize', resize)
})
onBeforeUnmount(() => { observer?.disconnect(); window.removeEventListener('resize', resize) })
</script>

<style scoped>
.land-trend { min-width: 0; color: var(--land-text, #e7eef6); }
.land-trend__legend { display: flex; flex-wrap: wrap; gap: 7px 14px; margin: 0; padding: 0; list-style: none; font-size: 13px; }
.land-trend__legend li { display: inline-flex; align-items: center; gap: 6px; min-width: 0; }
.land-trend__swatch { flex: none; width: 18px; height: 3px; border-radius: 2px; }
.land-trend__swatch--dashed { height: 0; border-top: 2px dashed; border-radius: 0; }
.land-trend__unit { margin: 10px 0 2px; font-size: 13px; color: var(--land-muted, #9db2c7); }
.land-trend__chart { display: block; width: 100%; height: 246px; overflow: visible; }
.land-trend__tick line { stroke: var(--land-line, #283952); stroke-width: 1; stroke-dasharray: 3 4; }
.land-trend__tick text, .land-trend__period text { fill: var(--land-muted, #9db2c7); font: 13px 'Pretendard', 'Malgun Gothic', sans-serif; }
.land-trend__period line, .land-trend__axis { stroke: var(--land-line, #283952); stroke-width: 1; }
.land-trend__baseline { stroke: var(--land-muted, #9db2c7); stroke-width: 1; stroke-dasharray: 5 4; }
.land-trend__line { fill: none; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.land-trend__point { stroke: var(--land-bg, #0c121e); stroke-width: 1.5; }
.land-trend__empty { display: flex; min-height: 150px; margin: 0; flex-direction: column; align-items: center; justify-content: center; gap: 8px; text-align: center; color: var(--land-muted, #9db2c7); font-size: 13px; }
.land-trend__empty span { max-width: 95%; font-size: 13px; }
.land-trend__note, .land-trend__table-note { margin: 4px 0 10px; color: var(--land-muted, #9db2c7); font-size: 13px; }
.land-trend__values { border-top: 1px solid var(--land-line, #283952); padding-top: 9px; font-size: 13px; }
.land-trend__values summary { cursor: pointer; width: fit-content; color: var(--land-accent, #7cc4ef); }
.land-trend__values summary:focus-visible, .land-trend__table-wrap:focus-visible { outline: 2px solid var(--land-accent, #7cc4ef); outline-offset: 3px; }
.land-trend__table-wrap { max-height: 260px; overflow: auto; margin-top: 9px; }
.land-trend__table-wrap table { width: 100%; border-collapse: collapse; font-size: var(--dash-font-body, 14px); }
.land-trend__table-wrap caption { padding: 0 0 7px; text-align: left; color: var(--land-muted, #9db2c7); caption-side: top; }
.land-trend__table-wrap th, .land-trend__table-wrap td { padding: 10px 8px; line-height: 1.5; text-align: right; border-bottom: 1px solid var(--land-line, #283952); white-space: nowrap; }
.land-trend__table-wrap th:first-child { text-align: left; }
.land-trend__table-wrap thead { color: var(--land-text, #e7eef6); background: var(--land-surface, #111a2a); }
.land-trend__table-note { margin-top: 9px; }
</style>
