import { computed, ref } from 'vue'

export const sessionState = ref('loading')
export const sessionRef = ref('')
export const canReadPopulation = computed(() => sessionState.value === 'authorized')
const csrf = ref('')
export const csrfToken = computed(() => csrf.value)
export const canLogout = computed(() => Boolean(csrf.value))
let version = 0

function setSession(state, session = {}) {
  if (state !== sessionState.value || sessionRef.value !== (session.sessionRef || '')) {
    window.dispatchEvent(new CustomEvent('portal:auth-changed'))
  }
  csrf.value = session.csrfToken || ''
  sessionRef.value = session.sessionRef || ''
  sessionState.value = state
}

export function denyPopulation(status) {
  version++
  if (status === 401) setSession('anonymous')
  else setSession('forbidden', { csrfToken: csrf.value, sessionRef: sessionRef.value })
}

export async function refreshSession() {
  const own = ++version
  let next = 'unavailable'
  let session = {}
  try {
    const response = await fetch('/api/session', { credentials: 'same-origin', cache: 'no-store', redirect: 'error' })
    if (response.status === 401) next = 'anonymous'
    else if (response.status === 403) next = 'forbidden'
    else if (response.ok) {
      session = await response.json()
      next = Array.isArray(session.permissions) && ['admin.access', 'dashboard.population.read'].every(p => session.permissions.includes(p)) ? 'authorized' : 'forbidden'
    }
  } catch { /* Public views continue to work when authentication is unavailable. */ }
  if (own === version) setSession(next, session)
}

export async function endSession() {
  const response = await fetch('/api/auth/logout', {
    method: 'POST', credentials: 'same-origin', redirect: 'error', headers: { 'X-CSRF-TOKEN': csrf.value },
  })
  if (!response.ok && response.status !== 401) throw new Error('로그아웃을 완료하지 못했습니다.')
  denyPopulation(401)
}
