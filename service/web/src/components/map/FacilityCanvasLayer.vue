<template>
	<div ref="layerEl" class="facility-canvas-layer" :class="{ 'has-selection': selectedKey != null }" :style="{ width: `${width}px`, height: `${height}px` }">
		<canvas ref="canvasEl" class="facility-canvas" tabindex="0" role="group"
			:data-facility-count="pointIndex.points.length"
			:aria-label="`개별 시설 ${pointIndex.points.length.toLocaleString('ko-KR')}개. 방향키로 시설을 선택하고 Escape 키로 정보를 닫습니다.`"
			:aria-describedby="details ? detailId : undefined" @keydown="onKey" @blur="onPointerLeave" />
		<div v-if="details" :id="detailId" class="facility-canvas-tip" role="status" aria-live="polite" @keydown.esc.stop.prevent="closeDetails">
			<div class="facility-canvas-tip-heading">
				<strong>{{ details.name || '시설' }}</strong>
				<button v-if="selectedKey != null" type="button" aria-label="시설 정보 닫기" @click="closeDetails">×</button>
			</div>
			<span v-if="details.kind || details.categoryLabel">{{ details.kind || details.categoryLabel }}</span>
			<p v-if="details.address">{{ details.address }}</p>
			<div v-if="selectedFacilities.length > 1" class="facility-canvas-tip-pager">
				<button type="button" aria-label="이전 시설" :disabled="selectedFacilityIndex <= 0" @click="selectNearby(-1)">이전</button>
				<span>겹친 시설 {{ selectedFacilityIndex + 1 }} / {{ selectedFacilities.length }}</span>
				<button type="button" aria-label="다음 시설" :disabled="selectedFacilityIndex >= selectedFacilities.length - 1" @click="selectNearby(1)">다음</button>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useId, watch } from 'vue'
import { buildFacilityPointIndex, facilityAppearance, hitTestFacility, hitTestFacilities, paintFacilityPoints } from '@/utils/facilityCanvas'

const props = defineProps({
	points: { type: Array, default: () => [] },
	width: { type: Number, required: true },
	height: { type: Number, required: true },
})
const layerEl = ref(null), canvasEl = ref(null)
const detailId = `facility-canvas-detail-${useId()}`
const hoverKey = shallowRef(null), selectedKey = shallowRef(null)
const selectedKeys = shallowRef([])
const pointIndex = computed(() => buildFacilityPointIndex(props.points, { width: props.width, height: props.height }))
const details = computed(() => pointIndex.value.byId.get(selectedKey.value ?? hoverKey.value) || null)
const selectedFacilities = computed(() => selectedKeys.value.map(key => pointIndex.value.byId.get(key)).filter(Boolean))
const selectedFacilityIndex = computed(() => selectedFacilities.value.findIndex(point => (point.id ?? point) === selectedKey.value))
const sprites = new Map()
let parent = null, mounted = false, paintFrame = null, hoverFrame = null
let dpr = 1, glyphsReady = false, drag = null, suppressClick = false, hoverPosition = null

function makeSprite(point) {
	const key = `${point.color || ''}:${point.icon || ''}`
	if (sprites.has(key)) return sprites.get(key)
	const appearance = facilityAppearance(point)
	const sprite = document.createElement('canvas')
	sprite.width = sprite.height = 20 * dpr
	const context = sprite.getContext('2d')
	context.scale(dpr, dpr)
	context.beginPath(); context.arc(10, 10, 8.5, 0, Math.PI * 2)
	context.fillStyle = '#09283e'; context.fill()
	context.strokeStyle = appearance.color; context.lineWidth = 1.25; context.stroke()
	if (glyphsReady) {
		context.fillStyle = appearance.color; context.font = '13px "Material Design Icons"'
		context.textAlign = 'center'; context.textBaseline = 'middle'
		context.fillText(appearance.glyph, 10, 10.5)
	}
	sprites.set(key, sprite)
	return sprite
}
function paint() {
	paintFrame = null
	if (!mounted || !canvasEl.value) return
	const canvas = canvasEl.value, context = canvas.getContext('2d')
	if (!context) return
	const nextDpr = Math.max(1, Math.min(2, window.devicePixelRatio || 1))
	if (nextDpr !== dpr) { dpr = nextDpr; sprites.clear() }
	const width = Math.max(1, Math.ceil(props.width * dpr)), height = Math.max(1, Math.ceil(props.height * dpr))
	if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height }
	paintFacilityPoints(context, pointIndex.value.points, makeSprite, { width: props.width, height: props.height, dpr })
	if (details.value) {
		context.beginPath(); context.arc(details.value.x, details.value.y, 12, 0, Math.PI * 2)
		context.strokeStyle = '#ecfbff'; context.lineWidth = 2; context.stroke()
	}
}
function queuePaint() { if (mounted && paintFrame == null) paintFrame = requestAnimationFrame(paint) }
function clearDetails() { hoverKey.value = null; selectedKey.value = null; selectedKeys.value = [] }
function closeDetails() { clearDetails(); canvasEl.value?.focus({ preventScroll: true }) }
function selectNearby(direction) {
	const point = selectedFacilities.value[selectedFacilityIndex.value + direction]
	if (point) selectedKey.value = point.id ?? point
}
function isControl(event) {
	const target = event.target
	if (!target?.closest) return false
	// Kakao's zoom slider is an unlabelled div between the two titled buttons.
	// Exclude the whole SDK control without relying on private CSS class names.
	const kakaoSurface = target.closest('.skmap')
	if (kakaoSurface) {
		for (let element = target; element && element !== kakaoSurface; element = element.parentElement) {
			const titles = new Set(Array.from(element.children || []).filter(child => child.tagName === 'BUTTON').map(child => child.title))
			if ((titles.has('확대') && titles.has('축소')) || (titles.has('지도') && titles.has('스카이뷰'))) return true
		}
	}
	if (target.closest('button,a,input,select,textarea,.facility-canvas-tip,.dark-map-controls,.map-mode,.analysis-map-legend,.map-legend,.dark-map-tip,.dark-map-source,.map-hint')) return true
	// A fullscreen map is itself a dialog. Only a dialog inside the map (such
	// as a facility list) should block hits on the canvas underneath it.
	const dialog = target.closest('[role="dialog"]')
	if (dialog && parent?.contains(dialog)) return true
	return !!target.closest('[role="button"]') && !target.closest('svg')
}
function localPoint(event) {
	const bounds = canvasEl.value?.getBoundingClientRect()
	if (!bounds?.width || !bounds.height) return null
	return { x: (event.clientX - bounds.left) * props.width / bounds.width, y: (event.clientY - bounds.top) * props.height / bounds.height }
}
function onPointerDown(event) {
	if (event.button !== 0 || isControl(event)) return
	suppressClick = false
	drag = { id: event.pointerId, x: event.clientX, y: event.clientY, moved: false }
}
function onPointerMove(event) {
	if (drag && event.pointerId === drag.id && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) > 5) {
		drag.moved = true; clearDetails()
	}
	if (drag?.moved || isControl(event)) { onPointerLeave(); return }
	hoverPosition = localPoint(event)
	if (hoverFrame == null) hoverFrame = requestAnimationFrame(() => {
		hoverFrame = null
		if (!mounted || drag?.moved) return
		const point = hoverPosition && hitTestFacility(pointIndex.value, hoverPosition.x, hoverPosition.y)
		hoverKey.value = point ? point.id ?? point : null
	})
}
function onPointerUp(event) {
	if (drag && event.pointerId === drag.id) { suppressClick = drag.moved; drag = null }
}
function onPointerLeave() {
	hoverPosition = null; hoverKey.value = null
	if (hoverFrame != null) { cancelAnimationFrame(hoverFrame); hoverFrame = null }
}
function onClick(event) {
	if (isControl(event)) return
	if (suppressClick) { suppressClick = false; return }
	const position = localPoint(event)
	const points = position ? hitTestFacilities(pointIndex.value, position.x, position.y) : []
	const point = points[0]
	selectedKeys.value = points.map(point => point.id ?? point)
	selectedKey.value = point ? point.id ?? point : null
	hoverKey.value = null
	if (point) { event.stopPropagation(); canvasEl.value?.focus({ preventScroll: true }) }
}
function onKey(event) {
	if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); clearDetails(); return }
	const direction = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
	if (!direction && !['Enter', ' '].includes(event.key)) return
	event.preventDefault(); event.stopPropagation()
	const points = pointIndex.value.points
	if (!points.length) return
	const current = points.indexOf(details.value)
	const index = current < 0 ? (direction === -1 ? points.length - 1 : 0) : (current + (direction || 0) + points.length) % points.length
	hoverKey.value = null; selectedKey.value = points[index].id ?? points[index]; selectedKeys.value = []
}
watch([pointIndex, details], queuePaint)
watch(pointIndex, index => { if (selectedKey.value != null && !index.byId.has(selectedKey.value)) clearDetails() })
onMounted(() => {
	mounted = true
	parent = layerEl.value.parentElement
	parent.addEventListener('pointerdown', onPointerDown, true)
	parent.addEventListener('pointermove', onPointerMove, true)
	parent.addEventListener('pointerleave', onPointerLeave)
	parent.addEventListener('click', onClick, true)
	window.addEventListener('pointerup', onPointerUp, true)
	window.addEventListener('pointercancel', onPointerUp, true)
	queuePaint()
	const fonts = document.fonts
	if (fonts) Promise.all([fonts.ready, fonts.load('13px "Material Design Icons"')]).then(() => {
		if (!mounted) return
		glyphsReady = true; sprites.clear(); queuePaint()
	}).catch(() => {})
})
onBeforeUnmount(() => {
	mounted = false
	parent?.removeEventListener('pointerdown', onPointerDown, true)
	parent?.removeEventListener('pointermove', onPointerMove, true)
	parent?.removeEventListener('pointerleave', onPointerLeave)
	parent?.removeEventListener('click', onClick, true)
	window.removeEventListener('pointerup', onPointerUp, true)
	window.removeEventListener('pointercancel', onPointerUp, true)
	if (paintFrame != null) cancelAnimationFrame(paintFrame)
	if (hoverFrame != null) cancelAnimationFrame(hoverFrame)
	sprites.clear(); parent = null
})
</script>

<style scoped>
.facility-canvas-layer { position: absolute; top: 0; left: 0; z-index: 2; pointer-events: none; overflow: hidden; }
.facility-canvas-layer.has-selection { z-index: 7; }
.facility-canvas { display: block; width: 100%; height: 100%; pointer-events: none; }
.facility-canvas:focus-visible { outline: 2px solid #b4f6ff; outline-offset: -3px; }
.facility-canvas-tip { position: absolute; top: 12px; right: 12px; max-width: min(300px, calc(100% - 76px)); padding: 9px 12px; border: 1px solid #57cfff66; border-radius: 8px; background: #152536; color: #b1d2e5; box-shadow: 0 6px 18px #0006; pointer-events: none; overflow-wrap: anywhere; font-size: 13px; line-height: 1.4; }
.has-selection .facility-canvas-tip { pointer-events: auto; }
.facility-canvas-tip-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.facility-canvas-tip strong { display: block; margin-bottom: 2px; color: #eafaff; font-size: 15px; }
.facility-canvas-tip button { color: #d6efff; border: 1px solid #446984; border-radius: 4px; background: #17354c; padding: 3px 7px; font: inherit; cursor: pointer; }
.facility-canvas-tip button:disabled { opacity: .4; cursor: default; }
.facility-canvas-tip button:focus-visible { outline: 2px solid #b4f6ff; outline-offset: 2px; }
.facility-canvas-tip-heading button { flex-shrink: 0; border: 0; padding: 0 2px; background: transparent; font-size: 22px; line-height: 1; }
.facility-canvas-tip-pager { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 8px; padding-top: 8px; border-top: 1px solid #446984; }
.facility-canvas-tip span { color: #72d9f1; font-size: 13px; }
.facility-canvas-tip p { margin: 4px 0 0; }
</style>
