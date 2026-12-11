<template>
  <div
    ref="element"
    class="map-hover-tooltip"
    :style="positionStyle"
    role="tooltip"
  >
    <div
      v-if="details.html"
      v-html="details.html"
    />
    <template v-else>
      <strong>{{ details.title }}</strong>
      <span
        v-if="details.text"
        class="map-hover-tooltip__text"
      >{{ details.text }}</span>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { mapTooltipPosition } from './mapTooltip.mjs'

const props = defineProps({ details: { type: Object, required: true } })
const element = ref(null), measured = ref({ width: 220, height: 80 })
let observer
const positionStyle = computed(() => {
	const position = mapTooltipPosition(props.details, props.details, measured.value)
	return {
		left: `${position.left}px`, top: `${position.top}px`,
		maxWidth: `${Math.min(300, Math.max(0, props.details.width - 16))}px`,
	}
})
function measure() {
	if (element.value) measured.value = { width: element.value.offsetWidth, height: element.value.offsetHeight }
}
onMounted(() => {
	measure()
	if (typeof ResizeObserver !== 'undefined') {
		observer = new ResizeObserver(measure)
		observer.observe(element.value)
	}
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<style scoped lang="scss">
.map-hover-tooltip {
	position: absolute; z-index: 20; width: max-content; box-sizing: border-box;
	padding: 10px 12px; border: 1px solid #64798c; border-radius: 6px;
	background: #152536; color: #f1f5f9; font-size: 13px; line-height: 1.55;
	box-shadow: 0 2px 8px #0003; pointer-events: none; overflow-wrap: anywhere; white-space: normal;
	:deep(*) { font-size: 13px !important; line-height: inherit !important; color: inherit !important; white-space: normal !important; }
	:deep(> div) { padding: 0 !important; min-width: 0 !important; }
	:deep(strong), :deep(b) { font-weight: 700; }
	.map-hover-tooltip__text { display: block; margin-top: 3px; white-space: pre-line !important; }
}
</style>
