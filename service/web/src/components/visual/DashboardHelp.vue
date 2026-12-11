<template>
  <div
    v-if="guide"
    class="dashboard-help-control"
  >
    <button
      ref="opener"
      type="button"
      class="dashboard-help-button"
      aria-haspopup="dialog"
      @click="open"
    >
      <span
        class="mdi mdi-help-circle-outline"
        aria-hidden="true"
      /> 도움말
    </button>
    <dialog
      ref="dialog"
      class="dashboard-help-dialog"
      :aria-labelledby="`${helpId}-title`"
      @click="closeBackdrop"
      @close="afterClose"
      @keydown.tab="keepFocus"
    >
      <header class="dashboard-help-header">
        <h2 :id="`${helpId}-title`">
          {{ guide.title }} 도움말
        </h2>
        <button
          ref="closeButton"
          type="button"
          class="dashboard-help-close"
          aria-label="도움말 닫기"
          @click="close"
        >
          닫기 <span
            class="mdi mdi-close"
            aria-hidden="true"
          />
        </button>
      </header>
      <div
        ref="content"
        class="dashboard-help-content"
        tabindex="0"
        :aria-label="`${guide.title} 사용 안내`"
      >
        <p class="dashboard-help-intro">
          {{ guide.intro }}
        </p>
        <section
          v-for="section in guide.sections"
          :key="section.title"
          class="dashboard-help-section"
        >
          <h3>{{ section.title }}</h3>
          <ol v-if="section.steps">
            <li
              v-for="step in section.steps"
              :key="step"
            >
              {{ step }}
            </li>
          </ol>
          <dl v-if="section.terms">
            <div
              v-for="term in section.terms"
              :key="term.label"
            >
              <dt>{{ term.label }}</dt>
              <dd>{{ term.text }}</dd>
            </div>
          </dl>
        </section>
      </div>
    </dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onDeactivated, ref, useId } from 'vue'
import { dashboardGuides } from '@/utils/dashboardGuides.mjs'

const props = defineProps({ service: { type: String, required: true } })
const guide = computed(() => dashboardGuides[props.service])
const helpId = `dashboard-guide-${useId()}`
const dialog = ref(null)
const opener = ref(null)
const content = ref(null)
const closeButton = ref(null)
let previousOverflow = null

function open() {
  if (!dialog.value || dialog.value.open) return
  dialog.value.showModal()
  previousOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  if (content.value) content.value.scrollTop = 0
}
function restoreScroll() {
  if (previousOverflow === null) return
  document.body.style.overflow = previousOverflow
  previousOverflow = null
}
function close() {
  dialog.value?.close()
  restoreScroll()
}
function afterClose() {
  restoreScroll()
  if (opener.value?.isConnected) opener.value.focus({ preventScroll: true })
}
function closeBackdrop(event) {
  if (event.target !== dialog.value) return
  const rect = dialog.value.getBoundingClientRect()
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) close()
}
function keepFocus(event) {
  if (event.shiftKey && document.activeElement === closeButton.value) {
    event.preventDefault()
    content.value?.focus()
  } else if (!event.shiftKey && document.activeElement === content.value) {
    event.preventDefault()
    closeButton.value?.focus()
  }
}
onDeactivated(close)
onBeforeUnmount(close)
</script>

<style scoped>
.dashboard-help-control { flex: none; }
.dashboard-help-button, .dashboard-help-close { display: inline-flex; align-items: center; justify-content: center; gap: 5px; padding: 7px 12px; border: 1px solid var(--dash-control-line, #42617c); border-radius: 6px; background: var(--dash-selected, #142c42); color: var(--dash-text, #eaf6ff); font: inherit; font-size: 14px; line-height: 1.5; white-space: nowrap; cursor: pointer; }
.dashboard-help-button:hover, .dashboard-help-close:hover { background: var(--dash-hover, #213c56); }
.dashboard-help-button:focus-visible, .dashboard-help-close:focus-visible, .dashboard-help-content:focus-visible { outline: 2px solid var(--dash-cyan, #72e7ff); outline-offset: 2px; }
.dashboard-help-dialog { box-sizing: border-box; width: min(780px, calc(100vw - 32px)); max-width: none; max-height: min(780px, calc(100dvh - 48px)); margin: auto; padding: 0; border: 1px solid var(--dash-control-line, #42617c); border-radius: 10px; background: var(--dash-bg, #101827); color: var(--dash-text, #eaf6ff); font-family: inherit; text-align: left; box-shadow: 0 18px 55px #0006; overflow: hidden; }
.dashboard-help-dialog[open] { display: flex; flex-direction: column; }
.dashboard-help-dialog::backdrop { background: rgb(0 0 0 / 55%); }
.dashboard-help-header { display: flex; flex: none; align-items: center; justify-content: space-between; gap: 16px; padding: 18px 22px; border-bottom: 1px solid var(--dash-line, #35455e); background: var(--dash-panel, #172131); }
.dashboard-help-header h2 { margin: 0; font-size: 20px; font-weight: 600; line-height: 1.4; overflow-wrap: anywhere; }
.dashboard-help-close { flex: none; }
.dashboard-help-content { min-height: 0; padding: 20px 24px 24px; overflow-y: auto; overscroll-behavior: contain; font-size: 14px; line-height: 1.75; white-space: normal; }
.dashboard-help-intro { margin: 0 0 20px; color: var(--dash-muted, #b3c4d5); }
.dashboard-help-section + .dashboard-help-section { margin-top: 22px; padding-top: 18px; border-top: 1px solid var(--dash-line, #35455e); }
.dashboard-help-section h3 { margin: 0 0 10px; font-size: 16px; font-weight: 600; }
.dashboard-help-section ol { margin: 0; padding-left: 22px; list-style: decimal; }
.dashboard-help-section li { display: list-item; list-style: decimal; }
.dashboard-help-section li + li { margin-top: 6px; }
.dashboard-help-section dl { margin: 0; }
.dashboard-help-section dl > div { display: grid; grid-template-columns: 125px minmax(0, 1fr); gap: 12px; }
.dashboard-help-section dl > div + div { margin-top: 10px; }
.dashboard-help-section dt { font-weight: 600; }
.dashboard-help-section dd { margin: 0; overflow-wrap: anywhere; }
@media (max-width: 600px) {
  .dashboard-help-dialog { width: calc(100vw - 24px); max-height: calc(100dvh - 24px); }
  .dashboard-help-header { align-items: flex-start; gap: 10px; padding: 14px 16px; }
  .dashboard-help-header h2 { font-size: 18px; }
  .dashboard-help-content { padding: 16px; }
  .dashboard-help-close { padding: 5px 8px; }
  .dashboard-help-section dl > div { grid-template-columns: 1fr; gap: 2px; }
}
</style>
