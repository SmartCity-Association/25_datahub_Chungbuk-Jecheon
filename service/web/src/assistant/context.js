import { shallowRef, ref, watchEffect, onMounted, onActivated, onDeactivated, onBeforeUnmount } from 'vue'

export const assistantContext = shallowRef(null)
// Menu/area are intentionally separate from the screen's numeric snapshot.
export const assistantSelection = shallowRef(null)
export const assistantOpenRequest = shallowRef({ id: 0, question: '' })
export const assistantIsOpen = ref(false)
export const assistantLayout = ref('modal')
let owner = null
let selectionOwner = null
let revision = 0

export function serviceForRoute(path = '') {
  const match = path.replace(/\/$/, '').match(/^\/visual\/(settlement|population|commerce|land-statistics)$/)
  return match ? match[1] === 'land-statistics' ? 'land' : match[1] : 'portal'
}

export function openAssistant(question = '') {
  assistantOpenRequest.value = { id: assistantOpenRequest.value.id + 1, question: String(question) }
}

// A kept-alive tab may remain mounted. Only the currently activated owner publishes.
export function useAssistantContext(service, producer, selectionProducer) {
  const token = Symbol(service)
  const active = ref(false)
  let previous = ''
  let previousSelection = ''
  const release = () => {
    active.value = false
    if (owner === token) { owner = null; assistantContext.value = null }
    if (selectionOwner === token) { selectionOwner = null; assistantSelection.value = null }
    previous = ''
    previousSelection = ''
  }
  onMounted(() => { active.value = true })
  onActivated(() => { active.value = true })
  onDeactivated(release)
  onBeforeUnmount(release)
  watchEffect(() => {
    if (!active.value) return
    const selection = selectionProducer?.()
    const fields = ['selectedMenu', 'selectedAreaName', 'route']
    const data = selection && fields.every(key => typeof selection[key] === 'string' && selection[key].trim())
      ? Object.fromEntries(fields.map(key => [key, selection[key].trim()])) : null
    const serialized = JSON.stringify(data)
    if (serialized === previousSelection && selectionOwner === token) return
    previousSelection = serialized
    selectionOwner = token
    assistantSelection.value = data
  }, { flush: 'sync' })
  watchEffect(() => {
    if (!active.value) return
    const data = producer()
    if (!data) {
      if (owner === token) { owner = null; assistantContext.value = null }
      previous = ''
      return
    }
    const serialized = JSON.stringify({ ...data, service })
    if (serialized === previous && owner === token) return
    previous = serialized
    owner = token
    assistantContext.value = { ...JSON.parse(serialized), contextVersion: ++revision }
  })
}

export function captureAssistantContext(route) {
  const data = assistantContext.value
  if (!data || data.route?.replace(/\/$/, '') !== route.replace(/\/$/, '')) return null
  return { ...JSON.parse(JSON.stringify(data)), capturedAt: new Date().toISOString() }
}

export function captureAssistantSelection(route = '') {
  const data = assistantSelection.value
  if (!data || data.route.replace(/\/$/, '') !== route.replace(/\/$/, '')) return null
  return { ...data }
}
