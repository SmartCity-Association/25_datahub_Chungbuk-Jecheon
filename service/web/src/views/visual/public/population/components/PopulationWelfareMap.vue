<template>
  <div class="welfare-map">
    <div
      ref="stage"
      class="welfare-map__stage"
      @pointermove="onPointerMove"
      @pointerleave="hoverCell = null"
    >
      <canvas
        v-if="mode === 'grid'"
        ref="canvas"
        aria-hidden="true"
        class="welfare-map__grid"
      />
      <dark-boundary-map
        ref="boundaryMap"
        :features="features"
        :selected-code="selectedCode"
        :style-by-code="styles"
        :overlays="labels"
        :tip-by-code="tips"
        :viewport="scopeView"
        :synchronized-view="true"
        height="100%"
        @select="$emit('select', $event)"
        @view-change="setView"
        @reset-view="resetScale"
      />
      <div class="map-scope-crumb">
        <button
          v-if="selectedSigun"
          type="button"
          class="btn-back"
          @click="$emit('reset')"
        >
          ← {{ region.shortName }} 전체
        </button>
        <strong>{{ selectedSigun || region.name }}</strong>
        <span>{{ mode === 'grid' ? '50m 격자' : scopeCount }}</span>
      </div>
      <div
        v-if="$slots.default"
        class="welfare-map__switch"
      >
        <slot />
      </div>
      <div
        v-if="hoverCell && mode === 'grid'"
        class="welfare-map__tooltip"
        role="status"
      >
        <strong>{{ hoverRegion }}</strong><br>50m 격자 · 65세 이상 연평균 생활인구
        <div
          v-for="item in welfareGridYears"
          :key="item"
          :class="{ 'welfare-map__current': item === year }"
        >
          {{ item }}년 {{ peopleText(item === welfareIndexYear ? hoverCell.current : hoverCell.prev) }}
        </div>
      </div>
      <div
        v-if="mode === 'grid' && gridMessage"
        class="welfare-map__notice"
        role="status"
      >
        {{ gridMessage }}
        <button
          v-if="gridError"
          type="button"
          class="btn-back"
          @click="queueGrid(true)"
        >
          다시 조회
        </button>
      </div>
    </div>
    <div class="map-legend welfare-map__legend">
      <div class="lg-title">
        {{ mode === 'grid' ? '65세 이상 생활인구' : '복지 취약성 지수 등급' }}
      </div>
      <small v-if="mode === 'grid'">{{ year }}년 연평균 · 50m 격자</small>
      <div
        v-for="[label, color] in legend"
        :key="label"
        class="lg-item"
      >
        <span
          class="lg-swatch"
          :style="{ background: color }"
        /><span>{{ label }}</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import DarkBoundaryMap from '@/components/map/DarkBoundaryMap.vue'
import { dongName, featureCentroid, sigunName } from '@/utils/boundaries'
import { numeric, escapeHtml, welfareDongCode } from '@/utils/populationDatamart.mjs'
import { projectLandPoint } from '@/utils/landMapViewport.mjs'
import { addGridPage, coversBounds, drawGrid, featureExtent, gridBands, gridFrame, gridQueryBounds, pickGridCell,
  scopeViewport, welfareBands, welfareGridYears, welfareIndexYear } from '@/utils/populationWelfareMap.mjs'
import { region } from '@/utils/region.mjs'

const props = defineProps({
  mode: { type: String, required: true },
  year: { type: Number, required: true },
  features: { type: Array, required: true },
  rows: { type: Array, default: () => [] },
  districtFeatures: { type: Array, required: true },
  selectedSigun: { type: String, default: null },
  selectedCode: { type: String, default: null },
  loadGrid: { type: Function, required: true },
})
defineEmits(['select', 'reset'])
const indexed = computed(() => new Map(props.rows.map(row => [String(row.mois_dong_cd), row])))
const boundaries = computed(() => new Map(props.features.map(f => [welfareDongCode(f), f])))
const scopeFeatures = computed(() => props.selectedSigun ? props.features.filter(f => sigunName(f) === props.selectedSigun) : props.features)
const scopeCount = computed(() => props.selectedSigun ? scopeFeatures.value.length + '개 읍면동' : props.districtFeatures.length + '개 ' + region.districtLabel)
const scopeCodes = computed(() => props.selectedSigun ? new Set(scopeFeatures.value.map(welfareDongCode)) : null)
const gradeColor = row => welfareBands.find(([label]) => label.startsWith(String(row?.wlfar_vlnrb_grd_nm) + ' '))?.[1]
const styles = computed(() => Object.fromEntries(props.features.map(f => {
  const code = welfareDongCode(f), inScope = !scopeCodes.value || scopeCodes.value.has(code)
  return [f.properties.adm_cd, {
    fillColor: gradeColor(indexed.value.get(code)) || '#475569',
    fillOpacity: props.mode === 'grid' ? 0 : inScope ? 0.95 : 0.20,
    strokeColor: props.mode === 'grid' ? '#91a6bc' : '#26354a', strokeWeight: inScope ? 0.7 : 0.35,
  }]
})))
function fmt(value, digits = 1) { return numeric(value)?.toFixed(digits) }
function peopleText(value) { return numeric(value) == null ? '자료 없음' : fmt(value, numeric(value) < 0.1 ? 2 : 1) + '명' }
const tips = computed(() => {
  if (props.mode !== 'index') return {}
  return Object.fromEntries(props.features.map(f => {
    const r = indexed.value.get(welfareDongCode(f))
    const tip = ['<strong>' + escapeHtml(sigunName(f) + ' ' + (r?.emd_nm || dongName(f))) + '</strong>']
    if (!r) tip.push('복지 취약성 지수 자료 없음')
    else {
      if (numeric(r.wlfar_vlnrb_idx) != null) tip.push('복지 취약성 지수 ' + fmt(r.wlfar_vlnrb_idx) + '점' + (numeric(r.ctpv_rnk) != null ? ' · ' + region.shortName + ' ' + fmt(r.ctpv_rnk, 0) + '위' : ''))
      if (r.wlfar_vlnrb_grd_nm) tip.push(escapeHtml(r.wlfar_vlnrb_grd_nm))
      if (r.crsp_se_nm) tip.push('대응 구분 · ' + escapeHtml(r.crsp_se_nm))
      if (r.wlfar_vlnrb_idx_hotspot_jgmt_nm) tip.push('핫스팟 · ' + escapeHtml(r.wlfar_vlnrb_idx_hotspot_jgmt_nm))
      if (numeric(r.eldrly_ppltn_rt) != null) tip.push('65세 이상 인구 비율 ' + fmt(r.eldrly_ppltn_rt) + '%')
    }
    return [f.properties.adm_cd, tip.join('<br>')]
  }))
})
const labels = computed(() => {
  const list = props.selectedSigun ? scopeFeatures.value : props.districtFeatures
  return list.map(f => {
    const row = indexed.value.get(welfareDongCode(f)), score = props.mode === 'index' && props.selectedSigun ? fmt(row?.wlfar_vlnrb_idx) : null
    return { ...featureCentroid(f), html: escapeHtml(props.selectedSigun ? row?.emd_nm || dongName(f) : sigunName(f)) + (score ? '<br>' + score : '') }
  })
})
const legend = computed(() => props.mode === 'index' ? welfareBands : gridBands.map(([, label, color]) => [label, color]).reverse())
const stage = ref(null), canvas = ref(null), boundaryMap = ref(null)
const size = shallowRef({ width: 0, height: 0 }), view = shallowRef(null)
const provinceExtent = computed(() => featureExtent(props.features))
const selectedExtent = computed(() => props.selectedSigun ? featureExtent(scopeFeatures.value) : null)
const scopeView = computed(() => scopeViewport(selectedExtent.value || provinceExtent.value, size.value.width, size.value.height))
const frame = computed(() => gridFrame(view.value, size.value.width, size.value.height))
const hoverCell = shallowRef(null), loading = ref(false), gridError = ref(''), empty = ref(false)
const hoverRegion = computed(() => {
  const code = hoverCell.value?.code, f = boundaries.value.get(code), r = indexed.value.get(code)
  return f ? sigunName(f) + ' ' + (r?.emd_nm || dongName(f)) : code || ''
})
const gridMessage = computed(() => gridError.value || (loading.value ? '격자 자료를 불러오는 중입니다.' : empty.value ? '현재 범위에 표시할 격자가 없습니다.' : ''))
let tiles = new Map(), requested = null, fetchedYear = null, count = 0
let observer, paintId, queryTimer, request
function setView(value) { view.value = value; hoverCell.value = null }
function resetScale() {
  if (scopeView.value) boundaryMap.value?.restoreViewport(scopeView.value)
}
function paintSoon() {
  if (paintId || !canvas.value) return
  paintId = requestAnimationFrame(() => {
    paintId = null
    const el = canvas.value, f = frame.value
    if (!el || !f) return
    const { width, height } = size.value, dpr = Math.min(2, window.devicePixelRatio || 1)
    const w = Math.round(width * dpr), h = Math.round(height * dpr)
    if (el.width !== w || el.height !== h) { el.width = w; el.height = h }
    const ctx = el.getContext('2d')
    if (!ctx) return
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, width, height)
    drawGrid(ctx, tiles, f, scopeCodes.value)
    ctx.scale(f.scale, f.scale)
    ctx.translate(-f.left, -f.top)
    ctx.lineWidth = 1.4 / f.scale
    ctx.strokeStyle = '#b9cada'
    ctx.stroke(cityPath())
  })
}
let cityOutlines
function cityPath() {
  if (cityOutlines) return cityOutlines
  cityOutlines = new Path2D()
  for (const f of props.districtFeatures) {
    const rings = f.geometry.type === 'Polygon' ? f.geometry.coordinates : f.geometry.coordinates.flat()
    for (const ring of rings) {
      ring.forEach((point, i) => {
        const [x, y] = projectLandPoint(point)
        if (i === 0) cityOutlines.moveTo(x, y)
        else cityOutlines.lineTo(x, y)
      })
      cityOutlines.closePath()
    }
  }
  return cityOutlines
}
function onPointerMove(event) {
  if (props.mode !== 'grid' || event.buttons || !frame.value || !event.target.closest('svg.dark-map-canvas')) { hoverCell.value = null; return }
  const rect = stage.value.getBoundingClientRect()
  hoverCell.value = pickGridCell(tiles, frame.value, event.clientX - rect.left, event.clientY - rect.top)
}

function reportMap() {
  if (!stage.value || loading.value || gridError.value || (props.mode === 'grid' && !frame.value)) {
    throw new Error(gridError.value || '지도 조회가 끝나면 다시 출력해 주세요.')
  }
  const svg = stage.value.querySelector('svg.dark-map-canvas')
  const areas = svg?.querySelectorAll('path.dark-map-area')
  if (!areas?.length) throw new Error('지도 경계를 불러온 뒤 다시 출력해 주세요.')
  const viewport = svg.viewBox.baseVal
  const scale = Math.min(1050 / viewport.width, 700 / viewport.height, 1.5)
  const result = document.createElement('canvas')
  result.width = Math.round(viewport.width * scale)
  result.height = Math.round(viewport.height * scale)
  const ctx = result.getContext('2d')
  ctx.fillStyle = '#10283d'
  ctx.fillRect(0, 0, result.width, result.height)
  if (props.mode === 'grid') {
    // Repaint synchronously so the captured grid and SVG share the current pan and zoom.
    ctx.save()
    ctx.scale(scale, scale)
    drawGrid(ctx, tiles, frame.value, scopeCodes.value)
    ctx.restore()
  }
  const transform = Array.from(svg.querySelector('g').transform.baseVal)
    .reduce((matrix, step) => matrix.multiply(step.matrix), new DOMMatrix())
  ctx.save()
  ctx.scale(scale, scale)
  ctx.transform(transform.a, transform.b, transform.c, transform.d, transform.e, transform.f)
  for (const area of areas) {
    const path = new Path2D(area.getAttribute('d'))
    ctx.fillStyle = area.getAttribute('fill')
    ctx.globalAlpha = Number(area.getAttribute('fill-opacity'))
    ctx.fill(path, 'evenodd')
    ctx.globalAlpha = 1
    ctx.strokeStyle = area.getAttribute('stroke')
    ctx.lineWidth = Number(area.getAttribute('stroke-width')) / transform.a
    ctx.stroke(path)
  }
  ctx.restore()
  ctx.scale(scale, scale)
  const bounds = svg.getBoundingClientRect()
  ctx.font = 'bold 12px sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  for (const label of stage.value.querySelectorAll('.dark-map-label')) {
    const rect = label.getBoundingClientRect()
    const x = rect.left + rect.width / 2 - bounds.left, y = rect.top + rect.height / 2 - bounds.top
    const text = label.innerText.replace(/\s+/g, ' ').trim()
    const width = ctx.measureText(text).width + 8
    ctx.fillStyle = '#152536'
    ctx.fillRect(x - width / 2, y - 8, width, 16)
    ctx.fillStyle = '#f3fbff'
    ctx.fillText(text, x, y)
  }
  return { title: props.mode === 'index' ? '고령인구 복지 취약성 지수 · 2025년 12월' : `65세 이상 생활인구 · ${props.year}년 연평균 · 50m 격자`,
    image: result.toDataURL('image/png'), legend: legend.value.map(([label, color]) => ({ label, color })) }
}
defineExpose({ reportMap })

function abortQuery() {
  clearTimeout(queryTimer)
  request?.abort()
  request = null
}
function queueGrid(force = false) {
  paintSoon()
  if (props.mode !== 'grid') return
  clearTimeout(queryTimer)
  const visible = gridQueryBounds(frame.value, provinceExtent.value, 0)
  if (!visible) { abortQuery(); requested = null; gridError.value = ''; loading.value = false; empty.value = true; return }
  if (!force && fetchedYear === props.year && coversBounds(requested, visible)) return
  const bounds = gridQueryBounds(frame.value, provinceExtent.value)
  abortQuery()
  requested = null
  loading.value = true
  empty.value = false
  gridError.value = ''
  queryTimer = setTimeout(() => fetchGrid(bounds), 120)
}
async function fetchGrid(bounds) {
  const controller = new AbortController()
  request = controller
  const year = props.year, data = new Map()
  requested = bounds; fetchedYear = year
  tiles = data; count = 0
  try {
    let after = null
    const cursors = new Set()
    do {
      const page = await props.loadGrid({ year, ...bounds, ...(after ? { after } : {}) }, controller.signal)
      if (controller.signal.aborted) return
      if (!Array.isArray(page?.rows)) throw new Error('격자 응답 형식 오류')
      count += addGridPage(data, page.rows, year)
      paintSoon()
      after = page.next
      if (after && cursors.has(after)) throw new Error('격자 페이지 중복')
      cursors.add(after)
    } while (after)
    empty.value = count === 0
  } catch {
    if (controller.signal.aborted) return
    tiles = new Map(); hoverCell.value = null
    gridError.value = '격자 자료를 불러오지 못했습니다.'
    paintSoon()
  } finally {
    if (!controller.signal.aborted) { loading.value = false; request = null }
  }
}
watch([frame, provinceExtent, scopeCodes], () => queueGrid())
watch(() => props.selectedSigun, value => { if (!value) boundaryMap.value?.fitBounds() })
watch(() => [props.year, props.mode], async () => {
  abortQuery()
  requested = null; tiles = new Map(); hoverCell.value = null; gridError.value = ''; empty.value = false; loading.value = false
  await nextTick()
  queueGrid()
})
onMounted(() => {
  observer = new ResizeObserver(() => {
    const rect = stage.value.getBoundingClientRect()
    size.value = { width: rect.width, height: rect.height }
    setView(boundaryMap.value.getViewport())
  })
  observer.observe(stage.value)
})
onBeforeUnmount(() => { observer?.disconnect(); abortQuery(); cancelAnimationFrame(paintId) })
</script>

<style scoped lang="scss">
.welfare-map { position: relative; min-width: 0; width: 100%; height: 100%; display: flex; flex-direction: column; }
.welfare-map__stage { position: relative; flex: 1; min-height: 0; border-radius: 10px; overflow: hidden; background: #10283d; }
.welfare-map__stage :deep(.dark-boundary-map) { background: transparent; }
.welfare-map__stage :deep(.dark-map-tip) { top: 65px; }
.welfare-map__stage :deep(.map-distance-scale) { right: 14px; left: auto; bottom: 36px; }
.welfare-map__grid { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
.welfare-map__switch { position: absolute; right: 14px; top: 14px; z-index: 4; }
.welfare-map__legend { position: absolute; z-index: 3; pointer-events: none; small { color: #a8bdcc; } }
.welfare-map__tooltip, .welfare-map__notice { position: absolute; z-index: 4; max-width: calc(100% - 90px); padding: 9px 12px; color: #f1f5f9; background: #152536; border: 1px solid #64798c; border-radius: 6px; font-size: 13px; }
.welfare-map__tooltip { top: 66px; left: 64px; pointer-events: none; line-height: 1.6; }
.welfare-map__current { font-weight: 700; color: #fff; }
.welfare-map__notice { left: 50%; top: 45%; transform: translateX(-50%); text-align: center; .btn-back { margin: 3px; } }
@container population-map (max-width: 500px) { .welfare-map__switch { top: 58px; max-width: calc(100% - 68px); } .welfare-map__tooltip { top: 112px; } }
@media (max-width: 600px) { .welfare-map__legend { position: static; margin-top: 8px; } }
</style>
