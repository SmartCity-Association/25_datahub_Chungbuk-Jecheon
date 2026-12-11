<template>
  <div id="app-wrap" :class="{ 'assistant-docked': allowed && assistantIsOpen && assistantLayout === 'docked', 'assistant-stacked': allowed && assistantIsOpen && assistantLayout === 'stacked' }">
    <RouterView v-if="allowed" :key="route.meta.administrative ? sessionRef : undefined" />
    <DashboardLayout v-else title="인구소멸 위험 진단">
      <section class="access-message" aria-live="polite">
        <p>{{ notices[sessionState] }}</p>
        <a v-if="sessionState === 'anonymous'" href="/api/auth/login">관리자 로그인</a>
        <button v-if="sessionState === 'unavailable'" type="button" @click="refreshSession">다시 확인</button>
      </section>
    </DashboardLayout>
    <AssistantLauncher v-if="allowed" :key="sessionState + sessionRef" />
  </div>
</template>
<script setup>
import { computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute } from 'vue-router'
import { canReadPopulation, sessionState, sessionRef, refreshSession, denyPopulation } from './session'
import DashboardLayout from './components/layout/DashboardLayout.vue'
import AssistantLauncher from './components/assistant/AssistantLauncher.vue'
import { assistantIsOpen, assistantLayout } from './assistant/context'
const route = useRoute()
const allowed = computed(() => !route.meta.administrative || canReadPopulation.value)
const notices = {
  loading: '관리자 권한을 확인하고 있습니다.',
  anonymous: '관리자 로그인이 필요합니다.',
  forbidden: '인구소멸 대시보드 조회 권한이 없습니다.',
  unavailable: '관리자 인증 서비스에 연결할 수 없습니다.',
}
watch(() => route.path, () => { refreshSession() }, { immediate: true })
function checkSession() { if (document.visibilityState === 'visible') refreshSession() }
function accessError(event) { if (event.detail?.service === 'population') denyPopulation(event.detail.status) }
onMounted(() => { document.addEventListener('visibilitychange', checkSession); window.addEventListener('portal:dashboard-access-error', accessError) })
onBeforeUnmount(() => { document.removeEventListener('visibilitychange', checkSession); window.removeEventListener('portal:dashboard-access-error', accessError) })
</script>
<style>
#app-wrap { --assistant-rail-width: clamp(340px, 26vw, 400px); }
#app-wrap.assistant-docked { padding-right: var(--assistant-rail-width); }
#app-wrap.assistant-docked > :not(.assistant-root) { min-width: 0; max-width: 100%; }
#app-wrap.assistant-stacked > .assistant-root { padding: 20px; background: #e5edf6; }
.access-message { margin: 3rem auto; text-align: center; }
.access-message a { color: var(--dash-cyan); }
</style>
