<template>
  <div
    ref="host"
    class="land-map"
    :class="{ 'land-map--plain': baseMode === 'plain', 'is-dragging': dragging }"
    :style="{ height }"
  >
    <canvas
      ref="canvas"
      class="land-map__canvas"
      role="img"
      tabindex="0"
      :aria-label="`${title}. 방향키로 이동하고 더하기와 빼기 키로 확대 및 축소합니다. Home 키로 전체 범위를 봅니다. 지역 선택은 상세 영역의 지역 선택 목록에서도 할 수 있습니다.`"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="cancelPointer"
      @lostpointercapture="cancelPointer"
      @pointerleave="onPointerLeave"
      @wheel.prevent="onWheel"
      @keydown="onKey"
      @blur="clearHover"
    />
    <div
      class="land-map__controls"
      aria-label="국토 통계 지도 조작"
    >
      <button
        type="button"
        :disabled="!shapeCount || (synchronizedView ? viewportLevel <= 1 : zoom >= MAX_ZOOM)"
        aria-label="지도 확대"
        @click="zoomAt(zoom * 1.5)"
      >
        ＋
      </button>
      <button
        type="button"
        :disabled="!shapeCount || (synchronizedView ? viewportLevel >= 14 : zoom <= 1)"
        aria-label="지도 축소"
        @click="zoomAt(zoom / 1.5)"
      >
        −
      </button>
      <button
        type="button"
        :disabled="!shapeCount"
        aria-label="지도 전체 보기"
        @click="resetView"
      >
        ⛶
      </button>
    </div>
    <map-hover-tooltip v-if="hoverLabel" :details="tooltipDetails" />
    <p
      v-if="!shapeCount"
      class="land-map__empty"
    >
      표시할 경계가 없습니다.
    </p>
    <div class="land-map__source">
      {{ baseMode === 'plain' ? '중립 배경 · 실제 배경지도 미연결' : '행정경계·격자 분석 지도' }}
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import MapHoverTooltip from '@/components/map/MapHoverTooltip.vue'
import { mapLevelResolution } from '@/utils/mapMarkerClusters'
import { projectLandPoint, landViewport, landViewTransform, landFitLevel, landMapLabelText, placeLandLabels } from '@/utils/landMapViewport.mjs'

const props = defineProps({
  features: { type: Array, default: () => [] },
  styleByCode: { type: Object, default: () => ({}) },
  tipByCode: { type: Object, default: () => ({}) },
  selectedCode: { type: String, default: '' },
  title: { type: String, default: '국토 통계 지도' },
  height: { type: String, default: '560px' },
  baseMode: { type: String, default: 'analysis' },
  gridLines: { type: Boolean, default: true },
  overlays: { type: Array, default: () => [] },
  synchronizedView: { type: Boolean, default: false },
  viewport: { type: Object, default: null },
})
const emit = defineEmits(['select', 'reset', 'view-change'])
const MAX_ZOOM = 32
const host = ref(null), canvas = ref(null)
const size = reactive({ width: 1, height: 1 })
const pan = reactive({ x: 0, y: 0 })
const zoom = ref(1), dragging = ref(false), shapeCount = ref(0)
const viewportLevel = ref(14)
const hoverCode = ref(''), hoverLabel = ref('')
const hoverPosition = reactive({ x: 0, y: 0 })
const hoverTip = computed(() => {
  const value = props.tipByCode[hoverCode.value]
  return typeof value === 'string' ? value : ''
})
const tooltipDetails = computed(() => ({ ...hoverPosition, ...size, title: hoverLabel.value, text: hoverTip.value }))
const labelOverlays = computed(() => props.overlays.map((overlay, order) => ({ ...overlay, order, text: landMapLabelText(overlay), point: projectLandPoint([overlay.lng, overlay.lat]) })).filter(label => label.point && label.text))

let mounted = false, observer = null, paintFrame = null, hoverFrame = null
let shapes = [], buckets = new Map(), broadShapes = [], bucketSize = 1
let world = { minX: 0, minY: 0, width: 1, height: 1 }, fitScale = 1, hitContext = null, pointer = null
let pendingHover = null

// Only geometry is projected. Values and statistical units remain with the parent.
function rebuild() {
  if (!mounted) return
  const previousView = props.synchronizedView && shapes.length ? getViewport() : props.viewport
  clearHover()
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
  const projected = []
  for (const feature of props.features) {
    const properties = feature?.properties || {}
    const rawId = properties.adm_cd ?? properties.code ?? feature?.id
    if (rawId == null) continue
    const geometry = feature?.geometry
    const polygons = geometry?.type === 'Polygon' ? [geometry.coordinates] : geometry?.type === 'MultiPolygon' ? geometry.coordinates : []
    const rings = []
    for (const polygon of polygons || []) {
      if (!Array.isArray(polygon)) continue
      for (const ring of polygon) {
        if (!Array.isArray(ring)) continue
        const points = ring.map(projectLandPoint)
        if (points.length < 3 || points.some(point => !point)) continue
        rings.push(points)
        for (const [x, y] of points) { minX = Math.min(minX, x); minY = Math.min(minY, y); maxX = Math.max(maxX, x); maxY = Math.max(maxY, y) }
      }
    }
    if (rings.length) projected.push({ id: String(rawId), name: String(properties.adm_nm || properties.name || rawId), rings })
  }
  shapes = []
  buckets = new Map()
  broadShapes = []
  world = projected.length ? { minX, minY, width: Math.max(1, maxX - minX), height: Math.max(1, maxY - minY) } : { minX: 0, minY: 0, width: 1, height: 1 }
  bucketSize = Math.max(world.width, world.height) / 64 || 1
  for (const feature of projected) {
    const path = new Path2D()
    const bounds = { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity }
    for (const ring of feature.rings) {
      ring.forEach(([rawX, rawY], index) => {
        const x = rawX - minX, y = rawY - minY
        if (index === 0) path.moveTo(x, y)
        else path.lineTo(x, y)
        bounds.left = Math.min(bounds.left, x); bounds.right = Math.max(bounds.right, x)
        bounds.top = Math.min(bounds.top, y); bounds.bottom = Math.max(bounds.bottom, y)
      })
      path.closePath()
    }
    const shape = { id: feature.id, name: feature.name, path, bounds, order: shapes.length }
    shapes.push(shape)
    const x0 = Math.floor(bounds.left / bucketSize), x1 = Math.floor(bounds.right / bucketSize)
    const y0 = Math.floor(bounds.top / bucketSize), y1 = Math.floor(bounds.bottom / bucketSize)
    if ((x1 - x0 + 1) * (y1 - y0 + 1) > 128) broadShapes.push(shape)
    else for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) {
      const key = `${x}:${y}`
      if (!buckets.has(key)) buckets.set(key, [])
      buckets.get(key).push(shape)
    }
  }
  shapeCount.value = shapes.length
  zoom.value = 1; pan.x = 0; pan.y = 0
  updateFit()
  if (!restoreViewport(previousView)) fitBounds()
  queuePaint()
}

function updateFit() {
  fitScale = Math.max(.000001, Math.min(Math.max(1, size.width - 48) / world.width, Math.max(1, size.height - 56) / world.height))
}
function transform() {
  const scale = fitScale * zoom.value
  return { scale, x: size.width / 2 + pan.x - world.width * scale / 2, y: size.height / 2 + pan.y - world.height * scale / 2 }
}
function getViewport() { return shapes.length ? landViewport(world, fitScale * zoom.value, pan) : null }
function restoreViewport(view) {
  if (!shapes.length) return false
  const next = landViewTransform(view, world, fitScale, props.synchronizedView)
  if (!next) return false
  zoom.value = next.zoom; pan.x = next.x; pan.y = next.y
  viewportLevel.value = getViewport().level
  clearHover(); queuePaint()
  return true
}
function publishViewport() {
  const view = getViewport()
  if (!view) return
  viewportLevel.value = view.level
  if (props.synchronizedView) emit('view-change', view)
}
function normalizeView() {
  if (props.synchronizedView) restoreViewport(getViewport())
  publishViewport()
}
function fitBounds() {
  cancelPointer()
  zoom.value = 1; pan.x = 0; pan.y = 0
  if (props.synchronizedView && shapes.length) {
    const view = getViewport()
    restoreViewport({ ...view, level: landFitLevel(view.metersPerPixel) })
  }
  publishViewport(); queuePaint()
}
function queuePaint() { if (mounted && paintFrame == null) paintFrame = requestAnimationFrame(paint) }
function paint() {
  paintFrame = null
  const element = canvas.value
  if (!mounted || !element) return
  const context = element.getContext('2d')
  if (!context) return
  const dpr = Math.max(1, Math.min(2, window.devicePixelRatio || 1))
  const width = Math.max(1, Math.round(size.width * dpr)), height = Math.max(1, Math.round(size.height * dpr))
  if (element.width !== width || element.height !== height) { element.width = width; element.height = height }
  context.setTransform(1, 0, 0, 1, 0, 0)
  context.clearRect(0, 0, width, height)
  const { scale, x, y } = transform()
  context.setTransform(dpr * scale, 0, 0, dpr * scale, dpr * x, dpr * y)
  const view = { left: -x / scale, top: -y / scale, right: (size.width - x) / scale, bottom: (size.height - y) / scale }
  const highlighted = []
  for (const shape of shapes) {
    const bounds = shape.bounds
    if (bounds.right < view.left || bounds.left > view.right || bounds.bottom < view.top || bounds.top > view.bottom) continue
    const style = props.styleByCode[shape.id] || {}
    if (style.hidden) continue
    if (shape.id === props.selectedCode || style.highlighted) { highlighted.push(shape); continue }
    drawShape(context, shape, style, scale, false)
  }
  highlighted.sort((a, b) => Number(a.id === props.selectedCode) - Number(b.id === props.selectedCode) || (props.styleByCode[a.id]?.zIndex || 0) - (props.styleByCode[b.id]?.zIndex || 0))
  for (const shape of highlighted) drawShape(context, shape, props.styleByCode[shape.id] || {}, scale, shape.id === props.selectedCode)
  context.globalAlpha = 1
  drawLabels(context, dpr, scale, x, y)
}
function drawShape(context, shape, style, scale, selected) {
  const opacity = Number(style.fillOpacity ?? .82)
  context.globalAlpha = Number.isFinite(opacity) ? Math.max(0, Math.min(1, opacity)) : .82
  context.fillStyle = style.fillColor || (props.baseMode === 'plain' ? '#b7c6d1' : '#244c67')
  context.fill(shape.path, 'evenodd')
  if (selected || style.highlighted || props.gridLines) {
    context.globalAlpha = 1
    context.strokeStyle = selected && !style.highlighted ? (props.baseMode === 'plain' ? '#183f80' : '#f4fcff') : (style.strokeColor || (props.baseMode === 'plain' ? '#71899c' : '#0a253b'))
    const weight = Number(style.strokeWeight ?? .65)
    const pixels = Math.max(selected ? 2.5 : 0, Number.isFinite(weight) ? Math.max(0, weight) : .65)
    if (pixels > 0) { context.lineWidth = pixels / scale; context.stroke(shape.path) }
  }
}
function drawLabels(context, dpr, scale, x, y) {
  context.setTransform(dpr, 0, 0, dpr, 0, 0)
  context.font = '600 13px "Noto Sans KR", sans-serif'
  context.textAlign = 'center'; context.textBaseline = 'middle'
  const candidates = labelOverlays.value.filter(label => !props.styleByCode[label.code]?.hidden).map(label => ({ ...label,
    x: (label.point[0] - world.minX) * scale + x, y: (label.point[1] - world.minY) * scale + y,
    width: context.measureText(label.text).width + 12,
    priority: (label.code === props.selectedCode ? 1000000 : props.styleByCode[label.code]?.highlighted ? 100000 : 0) + (Number(label.priority) || 0),
  }))
  const labels = placeLandLabels(candidates, size.width, size.height, [{ left: 8, right: 54, top: 8, bottom: 132 }])
  for (const label of labels) {
    context.fillStyle = props.baseMode === 'plain' ? '#fffffff0' : '#10283de8'
    context.fillRect(label.x - label.width / 2, label.y - 10, label.width, 20)
    context.fillStyle = label.color || (props.baseMode === 'plain' ? '#18364b' : '#edf8ff')
    context.fillText(label.text, label.x, label.y)
  }
}

function position(event) {
  const rect = canvas.value.getBoundingClientRect()
  return { x: event.clientX - rect.left, y: event.clientY - rect.top }
}
function hitTest(point) {
  if (!hitContext || !shapes.length) return null
  const { scale, x, y } = transform()
  const wx = (point.x - x) / scale, wy = (point.y - y) / scale
  const local = buckets.get(`${Math.floor(wx / bucketSize)}:${Math.floor(wy / bucketSize)}`) || []
  // Small cells use spatial buckets; broad administrative areas remain a short list.
  const candidates = broadShapes.length ? [...local, ...broadShapes].sort((a, b) => b.order - a.order) : local
  const start = broadShapes.length ? 0 : candidates.length - 1, step = broadShapes.length ? 1 : -1
  for (let index = start; index >= 0 && index < candidates.length; index += step) {
    const shape = candidates[index], bounds = shape.bounds
    if (props.styleByCode[shape.id]?.hidden || wx < bounds.left || wx > bounds.right || wy < bounds.top || wy > bounds.bottom) continue
    if (hitContext.isPointInPath(shape.path, wx, wy, 'evenodd')) return shape
  }
  return null
}
function clearHover() {
  hoverCode.value = ''; hoverLabel.value = ''; pendingHover = null
  if (hoverFrame != null) { cancelAnimationFrame(hoverFrame); hoverFrame = null }
}
function queueHover(point) {
  pendingHover = point
  if (hoverFrame != null) return
  hoverFrame = requestAnimationFrame(() => {
    hoverFrame = null
    if (!pendingHover || dragging.value) return
    const selected = hitTest(pendingHover)
    hoverCode.value = selected?.id || ''; hoverLabel.value = selected?.name || ''
    hoverPosition.x = pendingHover.x; hoverPosition.y = pendingHover.y
  })
}
function onPointerDown(event) {
  if (event.button !== 0 || pointer) return
  const point = position(event)
  pointer = { id: event.pointerId, x: point.x, y: point.y, panX: pan.x, panY: pan.y, moved: false }
  canvas.value.setPointerCapture(event.pointerId)
  clearHover()
}
function onPointerMove(event) {
  const point = position(event)
  if (pointer && pointer.id === event.pointerId) {
    const dx = point.x - pointer.x, dy = point.y - pointer.y
    if (Math.hypot(dx, dy) > 4) pointer.moved = true
    if (pointer.moved) {
      dragging.value = true
      pan.x = pointer.panX + dx; pan.y = pointer.panY + dy
      queuePaint()
    }
  } else if (!pointer) queueHover(point)
}
function onPointerUp(event) {
  if (!pointer || pointer.id !== event.pointerId) return
  const moved = pointer.moved, point = position(event)
  cancelPointer()
  if (moved) normalizeView()
  if (!moved) { const shape = hitTest(point); if (shape) emit('select', shape.id) }
  if (event.pointerType !== 'touch') queueHover(point)
}
function cancelPointer() {
  const previous = pointer
  pointer = null; dragging.value = false
  if (previous && canvas.value?.hasPointerCapture(previous.id)) canvas.value.releasePointerCapture(previous.id)
  clearHover()
}
function onPointerLeave() { if (!pointer) clearHover() }
function zoomAt(value, point = { x: size.width / 2, y: size.height / 2 }) {
  if (!shapes.length) return
  let next = Math.max(1, Math.min(MAX_ZOOM, value))
  if (props.synchronizedView && value !== zoom.value) {
    const resolution = getViewport().metersPerPixel
    const desired = Math.log2(resolution * zoom.value / value) + 3
    const level = Math.max(1, Math.min(14, value > zoom.value ? Math.floor(desired + 1e-8) : Math.ceil(desired - 1e-8)))
    next = zoom.value * resolution / mapLevelResolution(level)
  }
  const ratio = next / zoom.value
  pan.x = point.x - size.width / 2 - (point.x - size.width / 2 - pan.x) * ratio
  pan.y = point.y - size.height / 2 - (point.y - size.height / 2 - pan.y) * ratio
  zoom.value = next
  normalizeView()
  clearHover()
  queuePaint()
}
function onWheel(event) { zoomAt(zoom.value * Math.exp(-Math.max(-150, Math.min(150, event.deltaY)) * .002), position(event)) }
function resetView() {
  fitBounds()
  emit('reset')
}
function onKey(event) {
  if (event.ctrlKey || event.metaKey || event.altKey) return
  if (['+', '='].includes(event.key)) zoomAt(zoom.value * 1.5)
  else if (['-', '_'].includes(event.key)) zoomAt(zoom.value / 1.5)
  else if (event.key === 'Home') resetView()
  else if (event.key.startsWith('Arrow')) {
    const amount = event.shiftKey ? 100 : 40
    if (event.key === 'ArrowLeft') pan.x += amount
    if (event.key === 'ArrowRight') pan.x -= amount
    if (event.key === 'ArrowUp') pan.y += amount
    if (event.key === 'ArrowDown') pan.y -= amount
    normalizeView()
    clearHover(); queuePaint()
  } else return
  event.preventDefault()
}
function resize() {
  if (!host.value) return
  const rect = host.value.getBoundingClientRect()
  if (!(rect.width > 0 && rect.height > 0)) return
  const view = getViewport()
  size.width = Math.max(1, Math.round(rect.width)); size.height = Math.max(1, Math.round(rect.height))
  updateFit()
  if (view) restoreViewport(view)
  publishViewport()
  clearHover()
  queuePaint()
}

watch(() => props.features, rebuild)
watch(() => props.viewport, view => { if (mounted && view) restoreViewport(view) })
// Parents replace the style lookup when filters change; do not traverse 31k entries on every selection.
watch([() => props.styleByCode, () => props.selectedCode, () => props.gridLines, () => props.baseMode, () => props.overlays], () => { clearHover(); queuePaint() })
onMounted(() => {
  mounted = true
  hitContext = document.createElement('canvas').getContext('2d')
  resize(); rebuild()
  if (typeof ResizeObserver !== 'undefined') { observer = new ResizeObserver(resize); observer.observe(host.value) }
  else window.addEventListener('resize', resize)
})
onBeforeUnmount(() => {
  mounted = false
  observer?.disconnect()
  window.removeEventListener('resize', resize)
  cancelPointer()
  if (paintFrame != null) cancelAnimationFrame(paintFrame)
  shapes = []; buckets.clear(); broadShapes = []; hitContext = null
})

defineExpose({ fitBounds, resetView, getViewport, restoreViewport })
</script>

<style scoped>
.land-map { position: relative; overflow: hidden; min-height: 260px; isolation: isolate; border: 1px solid var(--land-line, #283952); border-radius: 10px; background: #172234; }
.land-map--plain { background: #edf2f5; border-color: #b4c5d0; }
.land-map__canvas { display: block; width: 100%; height: 100%; touch-action: none; cursor: grab; }
.is-dragging .land-map__canvas { cursor: grabbing; }
.land-map__canvas:focus-visible { outline: 3px solid var(--land-accent, #7cc4ef); outline-offset: -4px; }
.land-map__controls { position: absolute; z-index: 2; top: 14px; left: 14px; display: flex; flex-direction: column; gap: 6px; }
.land-map__controls button { display: grid; place-items: center; width: 32px; height: 32px; padding: 0; border: 1px solid var(--land-line, #283952); border-radius: 7px; color: var(--land-text, #e7eef6); background: var(--land-surface, #111a2a); font-size: 16px; cursor: pointer; }
.land-map__controls button:hover:not(:disabled) { background: #5079c9; color: #fff; }
.land-map__controls button:disabled { opacity: .45; cursor: default; }
.land-map__controls button:focus-visible { outline: 2px solid var(--land-accent, #7cc4ef); outline-offset: 2px; }
.land-map__empty { position: absolute; inset: 0; display: grid; place-items: center; margin: 0; color: var(--land-muted, #9db2c7); pointer-events: none; }
.land-map--plain .land-map__empty { color: #476374; }
.land-map__source { position: absolute; bottom: 10px; right: 14px; max-width: calc(100% - 254px); padding: 3px 7px; border-radius: 4px; background: var(--land-surface, #111a2a); color: var(--land-muted, #9db2c7); font-size: 13px; text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; pointer-events: none; }
.land-map--plain .land-map__source { background: #ffffffe6; color: #526c7c; }
</style>
