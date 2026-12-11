export class AssistantStreamError extends Error {
  constructor(code, message, status = 0) {
    super(message)
    this.name = 'AssistantStreamError'
    this.code = code
    this.status = status
  }
}

// IDs belong to the frame that explicitly supplies them. The separate cursor
// also tracks id-only frames, without assigning one ID to several token frames.
export function createSseParser(onEvent, { onId } = {}) {
  let line = ''
  let skipLf = false
  let firstCharacter = true
  let event = ''
  let id
  let data = []
  let lastEventId = ''

  function completeLine() {
    const current = line
    line = ''
    if (current === '') {
      const frame = data.length ? { event: event || 'message', id, data: data.join('\n') } : null
      // Commit the cursor only when the frame is complete. Advancing it on an
      // id line before EOF could skip a token that was never delivered.
      if (id !== undefined) {
        lastEventId = id
        if (onId) onId(id)
      }
      event = ''
      id = undefined
      data = []
      if (frame) onEvent(frame)
      return
    }
    if (current.startsWith(':')) return
    const colon = current.indexOf(':')
    const field = colon < 0 ? current : current.slice(0, colon)
    let value = colon < 0 ? '' : current.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'data') data.push(value)
    if (field === 'event') event = value
    if (field === 'id' && !value.includes('\0')) {
      id = value
    }
  }

  return {
    push(text) {
      for (const character of text) {
        if (firstCharacter) {
          firstCharacter = false
          if (character === '\uFEFF') continue
        }
        if (skipLf) {
          skipLf = false
          if (character === '\n') continue
        }
        if (character === '\r' || character === '\n') {
          completeLine()
          skipLf = character === '\r'
        } else {
          line += character
        }
      }
    },
    get lastEventId() { return lastEventId },
  }
}

function throwIfAborted(signal) {
  if (signal && signal.aborted) {
    throw signal.reason || new DOMException('요청을 취소했습니다.', 'AbortError')
  }
}

function decodeData(frame) {
  if (frame.data === '[DONE]') return { type: 'done' }
  if (frame.data === '') return null
  try {
    return JSON.parse(frame.data)
  } catch {
    // Named token events may carry plain text; the normal message event uses
    // the documented JSON envelope and must not silently accept broken JSON.
    if (frame.event === 'token' || frame.event === 'done') return frame.data
    throw new AssistantStreamError('ASSISTANT_INVALID_SSE', '챗봇 응답 형식을 확인할 수 없습니다.')
  }
}

function eventError(data) {
  const payload = data && data.type === 'error' ? data.data : data
  const detail = (payload && payload.error) || payload || {}
  return new AssistantStreamError(
    detail.code || detail.error_code || 'ASSISTANT_STREAM_FAILED',
    typeof detail === 'string' ? detail : (detail.message || '챗봇이 답변을 완료하지 못했습니다.'),
    Number.isInteger(detail.status) ? detail.status : 0,
  )
}

// Resolve only on an explicit terminal event. A closed connection by itself is
// not a completed answer; callers can resume it using the stream ID and cursor.
export async function readAssistantSse(response, { signal, onEvent = () => {}, onId, idleTimeoutMs = 45000 } = {}) {
  throwIfAborted(signal)
  const contentType = (response.headers.get('content-type') || '').split(';')[0].trim().toLowerCase()
  if (contentType !== 'text/event-stream' || !response.body) {
    throw new AssistantStreamError('ASSISTANT_INVALID_SSE', '챗봇 스트리밍 응답을 확인할 수 없습니다.', response.status)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  const idleLimit = Number.isFinite(idleTimeoutMs) && idleTimeoutMs > 0 ? idleTimeoutMs : 45000
  let completed = false
  const parser = createSseParser((frame) => {
    if (completed) return
    const data = decodeData(frame)
    const normalized = { event: frame.event, id: frame.id, data }
    onEvent(normalized)
    if (frame.event === 'error' || (data && data.type === 'error')) throw eventError(data)
    if (frame.event === 'done' || frame.data === '[DONE]' || (data && data.type === 'done')) completed = true
  }, { onId })
  const cancelOnAbort = () => { reader.cancel().catch(() => {}) }
  if (signal) signal.addEventListener('abort', cancelOnAbort, { once: true })

  try {
    while (!completed) {
      throwIfAborted(signal)
      let chunk
      let idleTimer
      try {
        // Every received chunk, including SSE comments/heartbeats, starts a new
        // idle interval. Cancelling the reader also closes its fetch body.
        chunk = await Promise.race([
          reader.read(),
          new Promise((resolve, reject) => {
            idleTimer = setTimeout(() => {
              reject(new AssistantStreamError('ASSISTANT_STREAM_TIMEOUT', '챗봇 응답을 기다리는 시간이 초과되었습니다.'))
              reader.cancel().catch(() => {})
            }, idleLimit)
          }),
        ])
      } catch (error) {
        throwIfAborted(signal)
        if (error && error.code === 'ASSISTANT_STREAM_TIMEOUT') throw error
        throw new AssistantStreamError('ASSISTANT_NETWORK_ERROR', '챗봇 연결이 끊겼습니다. 잠시 후 다시 시도해 주세요.')
      } finally { clearTimeout(idleTimer) }
      throwIfAborted(signal)
      let text
      try {
        text = chunk.done ? decoder.decode() : decoder.decode(chunk.value, { stream: true })
      } catch {
        throw new AssistantStreamError('ASSISTANT_INVALID_SSE', '챗봇 응답의 문자 인코딩이 올바르지 않습니다.')
      }
      parser.push(text)
      if (chunk.done) break
    }
    if (!completed) {
      throw new AssistantStreamError('ASSISTANT_STREAM_TRUNCATED', '답변 수신이 중단되었습니다. 연결을 다시 확인해 주세요.')
    }
    return { completed: true, lastEventId: parser.lastEventId }
  } finally {
    if (signal) signal.removeEventListener('abort', cancelOnAbort)
    try { await reader.cancel() } catch { /* The reader may already be closed. */ }
    reader.releaseLock()
  }
}
