<template>
  <button
    v-if="visible"
    type="button"
    class="report-trigger"
    aria-haspopup="dialog"
    @click="openPreview"
  >
    <span
      class="mdi mdi-printer-outline"
      aria-hidden="true"
    /> 보고서 출력
  </button>
  <Teleport to="body">
    <dialog
      ref="dialog"
      class="report-dialog"
      aria-label="보고서 출력"
      @close="clearPreview"
    >
      <div class="report-toolbar">
        <strong>보고서 미리보기</strong>
        <button
          v-if="html"
          type="button"
          :disabled="!ready || printing"
          @click="printReport"
        >
          인쇄 / PDF 저장
        </button>
        <button
          type="button"
          autofocus
          aria-label="미리보기 닫기"
          @click="close"
        >
          닫기
        </button>
      </div>
      <p
        v-if="message"
        role="status"
      >
        {{ message }}
      </p>
      <iframe
        v-if="html"
        ref="frame"
        title="보고서 미리보기"
        sandbox="allow-same-origin allow-modals"
        :srcdoc="html"
        @load="frameLoaded"
      />
    </dialog>
  </Teleport>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { sessionRef, csrfToken, canReadPopulation, denyPopulation, refreshSession } from '@/session.js'

const props = defineProps({
  service: { type: String, required: true },
  getReport: { type: Function, required: true },
})
const dialog = ref(null), frame = ref(null)
const html = ref(''), message = ref(''), ready = ref(false), printing = ref(false)
const visible = computed(() => Boolean(sessionRef.value) && (props.service !== 'population' || canReadPopulation.value))
const endpoint = () => '/api/assistant/reports/' + props.service
let operation

function clearPreview() {
  operation?.abort()
  operation = null
  html.value = ''
  message.value = ''
  ready.value = false
  printing.value = false
}
function close() {
  if (dialog.value?.open) dialog.value.close()
}
watch([visible, sessionRef], ([allowed, id], [, oldId]) => {
  if (!allowed || id !== oldId) { clearPreview(); close() }
})

function requireAccess(response) {
  if (response.status === 401) {
    denyPopulation(401)
    throw new Error('로그인 세션이 만료되었습니다.')
  }
  if (response.status === 403) {
    html.value = ''
    refreshSession().catch(() => {})
    throw new Error('보고서 출력 권한을 확인해 주세요.')
  }
  if (!response.ok) throw new Error('보고서를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.')
}

async function openPreview() {
  if (!visible.value || dialog.value?.open) return
  clearPreview()
  const controller = new AbortController()
  operation = controller
  dialog.value.showModal()
  message.value = '선택한 조건으로 보고서를 준비하고 있습니다.'
  try {
    const snapshot = await props.getReport()
    if (controller.signal.aborted) return
    const response = await fetch(endpoint(), {
      method: 'POST', credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken.value },
      body: JSON.stringify(snapshot),
    })
    requireAccess(response)
    if (!response.headers.get('content-type')?.startsWith('text/html')) throw new Error('보고서 응답을 확인할 수 없습니다.')
    const content = await response.text()
    if (!controller.signal.aborted) { html.value = content; message.value = '' }
  } catch (error) { if (!controller.signal.aborted) message.value = error.message || '보고서를 준비할 수 없습니다.' }
}

async function frameLoaded() {
  const doc = frame.value?.contentDocument
  if (!doc?.querySelector('.sheet')) return
  await doc.fonts?.ready
  if (frame.value?.contentDocument === doc) ready.value = true
}
async function printReport() {
  if (!ready.value || printing.value || !operation) return
  const { signal } = operation
  printing.value = true
  try {
    const response = await fetch(endpoint(), { credentials: 'same-origin', cache: 'no-store', signal })
    requireAccess(response)
    if (!signal.aborted) { frame.value.contentWindow.focus(); frame.value.contentWindow.print() }
  } catch (error) { if (!signal.aborted) message.value = error.message || '인쇄할 수 없습니다.' }
  finally { printing.value = false }
}
onBeforeUnmount(() => operation?.abort())
</script>

<style scoped>
.report-trigger{margin-left:auto;padding:5px 13px;border:1px solid var(--dash-line,#49657b);border-radius:6px;background:var(--dash-panel,#1c293d);color:var(--dash-text,#e7eef6);font:inherit;font-weight:600;cursor:pointer}
.report-trigger:hover,.report-trigger:focus-visible{border-color:var(--dash-accent,#8ed4f3)}
.report-dialog{width:min(960px,95vw);height:90vh;height:90dvh;max-width:96vw;max-height:95vh;padding:0;border:1px solid #607389;border-radius:9px;background:#e8edf1;color:#20364a}
.report-dialog[open]{display:flex;flex-direction:column}.report-dialog::backdrop{background:#081221aa}
.report-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding:12px 16px;background:#fff;border-bottom:1px solid #d0d9e2}
.report-toolbar strong{margin-right:auto}.report-toolbar button{border:1px solid #91a3b4;border-radius:5px;background:white;color:#23384c;padding:5px 12px;font:inherit;cursor:pointer}
.report-toolbar button:disabled{opacity:.5;cursor:default}.report-dialog iframe{flex:1;min-height:0;width:100%;border:0;background:white}.report-dialog p{margin:14px 18px}
</style>
