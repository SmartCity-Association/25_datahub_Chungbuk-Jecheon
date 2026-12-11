import { runtimeSetting } from '../utils/runtimeConfig.mjs'
import { AssistantStreamError, readAssistantSse } from './sse.mjs'

const DEFAULT_API_BASE = '/api/assistant'

function apiBase() {
  const configured = runtimeSetting('assistantApiBase', DEFAULT_API_BASE)
  const origin = window.location.origin
  let url
  try { url = new URL(configured, origin) } catch {
    throw new AssistantStreamError('ASSISTANT_INVALID_API_BASE', '챗봇 연결 주소 설정을 확인해 주세요.')
  }
  if (url.origin !== origin || !/^https?:$/.test(url.protocol) || url.username || url.password || url.search || url.hash || url.pathname.startsWith('//') || configured.includes('\\')) {
    throw new AssistantStreamError('ASSISTANT_INVALID_API_BASE', '챗봇은 포털과 같은 출처의 서버에만 연결할 수 있습니다.')
  }
  return url.pathname.replace(/\/+$/, '')
}

function abortIfNeeded(signal) {
  if (signal && signal.aborted) throw signal.reason || new DOMException('요청을 취소했습니다.', 'AbortError')
}

function requestUrl(path) {
  const origin = window.location.origin
  const base = apiBase()
  const url = new URL(`${base}${path}`, origin)
  // Validate the combined URL as well: a pathname beginning with // is a host reference.
  if (url.origin !== origin || !url.pathname.startsWith(`${base}/`) || url.search || url.hash) {
    throw new AssistantStreamError('ASSISTANT_INVALID_API_BASE', '챗봇 연결 주소 설정을 확인해 주세요.')
  }
  return url.href
}

async function request(path, { method = 'GET', body, signal, headers = {} } = {}) {
  abortIfNeeded(signal)
  const url = requestUrl(path)
  let response
  try {
    response = await fetch(url, {
      method,
      credentials: 'same-origin',
      mode: 'same-origin',
      // Reject 3xx responses instead of following an API-supplied Location.
      redirect: 'error',
      cache: 'no-store',
      signal,
      headers: { ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}), ...headers },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    })
  } catch (error) {
    abortIfNeeded(signal)
    if (error && error.name === 'AbortError') throw error
    throw new AssistantStreamError('ASSISTANT_NETWORK_ERROR', '챗봇 서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.')
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    abortIfNeeded(signal)
    const detail = payload && payload.error
    const fallback = response.status === 401
      ? ['ASSISTANT_SESSION_EXPIRED', '대화 세션이 만료되었습니다. 새 대화를 시작해 주세요.']
      : response.status === 410
        ? ['ASSISTANT_STREAM_EXPIRED', '이 답변의 재연결 시간이 만료되었습니다. 다시 질문해 주세요.']
        : ['ASSISTANT_REQUEST_FAILED', '챗봇 요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.']
    throw new AssistantStreamError((detail && detail.code) || fallback[0], (detail && detail.message) || fallback[1], response.status)
  }
  return response
}

async function jsonRequest(path, options) {
  const response = await request(path, options)
  if (response.status === 204) return null
  const contentType = (response.headers.get('content-type') || '').toLowerCase()
  if (!contentType.includes('application/json')) {
    throw new AssistantStreamError('ASSISTANT_INVALID_RESPONSE', '챗봇 서버 연결 경로를 확인해 주세요.', response.status)
  }
  try { return await response.json() } catch {
    abortIfNeeded(options && options.signal)
    throw new AssistantStreamError('ASSISTANT_INVALID_RESPONSE', '챗봇 응답 형식을 확인할 수 없습니다.', response.status)
  }
}

export async function getAssistantHealth({ signal } = {}) {
  const health = await jsonRequest('/health', { signal })
  if (!health || !['ready', 'unconfigured', 'unknown', 'unavailable'].includes(health.status) || health.mode !== 'remote') {
    throw new AssistantStreamError('ASSISTANT_INVALID_RESPONSE', '챗봇 준비 상태를 확인할 수 없습니다.')
  }
  return { ...health, allowDemoContext: health.allowDemoContext === true }
}

function requestScope({ context, mode }) {
  return Object.fromEntries(Object.entries({ context, mode }).filter(([, value]) => value !== undefined))
}

export async function getAssistantSuggestions({ context, mode, signal } = {}) {
  const result = await jsonRequest('/suggestions', { method: 'POST', body: requestScope({ context, mode }), signal })
  abortIfNeeded(signal)
  const questions = result && result.questions
  if (result?.source !== 'ai' || !Array.isArray(questions) || questions.length !== 3 ||
    questions.some(question => typeof question !== 'string' || !question.trim() || question.trim().length > 120 || [...question].some(character => character.charCodeAt(0) < 32 || character.charCodeAt(0) === 127)) ||
    new Set(questions.map(question => question.trim().toLowerCase())).size !== 3) {
    throw new AssistantStreamError('ASSISTANT_INVALID_RESPONSE', 'AI 추천 질문의 응답 형식을 확인할 수 없습니다.')
  }
  return { questions: questions.map(question => question.trim()), source: 'ai' }
}

export async function createConversation({ context, mode, signal } = {}) {
  const conversation = await jsonRequest('/conversations', { method: 'POST', body: requestScope({ context, mode }), signal })
  if (!conversation || typeof conversation.id !== 'string' || !conversation.id) {
    throw new AssistantStreamError('ASSISTANT_INVALID_RESPONSE', '새 대화를 시작하지 못했습니다.')
  }
  return conversation
}

export async function streamAssistantMessage({ conversationId, question, context, mode, signal, onEvent = () => {} }) {
  let streamId = null
  let lastEventId = ''
  let resuming = false
  const seenIds = new Set()
  const read = (response) => readAssistantSse(response, {
    signal,
    onId: (id) => { if (!resuming || !seenIds.has(id) || id === '') lastEventId = id },
    onEvent: (event) => {
      if (event.event === 'stream' && event.data && typeof event.data.stream_id === 'string') streamId = event.data.stream_id
      if (resuming && event.id && seenIds.has(event.id)) return
      if (event.id) seenIds.add(event.id)
      onEvent(event)
    },
  })
  const body = { conversationId, question, ...requestScope({ context, mode }) }
  try {
    await read(await request('/messages', { method: 'POST', body, signal, headers: { Accept: 'text/event-stream' } }))
  } catch (error) {
    abortIfNeeded(signal)
    if (!streamId || !['ASSISTANT_STREAM_TRUNCATED', 'ASSISTANT_NETWORK_ERROR', 'ASSISTANT_STREAM_TIMEOUT'].includes(error.code)) throw error
    resuming = true
    const path = `/messages/${encodeURIComponent(conversationId)}/stream/${encodeURIComponent(streamId)}`
    await read(await request(path, {
      signal,
      headers: { Accept: 'text/event-stream', ...(lastEventId ? { 'Last-Event-ID': lastEventId } : {}) },
    }))
  }
  return { conversationId, streamId, lastEventId }
}

export function sendAssistantFeedback(body, { signal } = {}) {
  return jsonRequest('/feedback', { method: 'POST', body, signal })
}

export function clearAssistantSession({ signal } = {}) {
  return jsonRequest('/session', { method: 'DELETE', signal })
}
