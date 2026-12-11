<template>
  <div
    class="assistant-root"
    :class="{ 'assistant-dark': isDashboard }"
  >
    <button
      v-if="!isOpen"
      ref="launcher"
      type="button"
      class="assistant-launcher"
      aria-haspopup="dialog"
      :aria-expanded="isOpen"
      aria-controls="portal-assistant"
      @click="openAssistant()"
    >
      <AssistantMascot class="assistant-launcher-mascot" /><span>포털 도우미</span><span class="assistant-launcher-dot" />
    </button>
    <AssistantPanel
      v-if="loaded"
      :open="isOpen"
      :request="assistantOpenRequest"
      :layout="assistantLayout"
      @close="close"
    />
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, defineAsyncComponent, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { assistantOpenRequest, assistantIsOpen as isOpen, assistantLayout, openAssistant, serviceForRoute } from '@/assistant/context'
import AssistantMascot from './AssistantMascot.vue'
const AssistantPanel = defineAsyncComponent(() => import('./AssistantPanel.vue'))
const route = useRoute()
const isDashboard = computed(() => serviceForRoute(route.path) !== 'portal')
const loaded = ref(false)
const launcher = ref(null)
let returnFocus = null
let desktopQuery = null
let mobileQuery = null
function updateLayout() {
  assistantLayout.value = desktopQuery.matches ? 'docked' : mobileQuery.matches ? 'modal' : 'stacked'
}
onMounted(() => {
  desktopQuery = window.matchMedia('(min-width: 1280px)')
  mobileQuery = window.matchMedia('(max-width: 600px)')
  desktopQuery.addEventListener('change', updateLayout)
  mobileQuery.addEventListener('change', updateLayout)
  updateLayout()
})
onBeforeUnmount(() => {
  desktopQuery?.removeEventListener('change', updateLayout)
  mobileQuery?.removeEventListener('change', updateLayout)
  isOpen.value = false
})
watch(assistantOpenRequest, () => {
  if (!isOpen.value) returnFocus = document.activeElement
  loaded.value = true
  isOpen.value = true
})
async function close() {
  isOpen.value = false
  await nextTick()
  if (returnFocus?.isConnected) returnFocus.focus()
  else launcher.value?.focus()
}
</script>

<style lang="scss">
.assistant-root {
  --as-bg: #f7faff; --as-panel: #fff; --as-text: #182b41; --as-muted: #546b83; --as-line: #ccdce9; --as-accent: #126486; --as-soft: #e2f1fa; --as-user: #deedfb;
  font-family: 'Pretendard', 'Malgun Gothic', sans-serif; color: var(--as-text); font-size: 14px; line-height: 1.6;
  color-scheme: light;
  &.assistant-dark .assistant-launcher { --as-bg: #0b1c2d; --as-text: #edf6ff; --as-accent: #70def4; color: #edf6ff; }
  button, input, select, textarea { font: inherit; }
  button { cursor: pointer; }
  button:disabled { cursor: not-allowed; opacity: .5; }
  button:focus-visible, a:focus-visible, textarea:focus-visible, summary:focus-visible { outline: 3px solid var(--as-accent); outline-offset: 3px; }
}
.assistant-launcher { position: fixed; right: 28px; bottom: 26px; z-index: 1050; display: flex; align-items: center; gap: 10px; border: 1px solid var(--as-accent); border-radius: 32px; padding: 5px 17px 5px 5px; background: var(--as-bg); color: var(--as-text); box-shadow: 0 8px 32px #00162f38; font-weight: 700 !important; }
.assistant-launcher-mascot { --assistant-mascot-size: 44px; box-shadow: 0 0 0 1px #8e54cf26; }
.assistant-launcher-dot { width: 6px; height: 6px; border-radius: 50%; background: #a36be0; }
@media(max-width: 600px) { .assistant-launcher { right: 16px; bottom: max(16px, env(safe-area-inset-bottom)); } }
</style>
