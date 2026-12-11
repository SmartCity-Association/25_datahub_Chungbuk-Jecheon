import { Transform } from 'node:stream'

const MAX_FRAME_BYTES = 256 * 1024
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const BOM = [0xef, 0xbb, 0xbf]

// Observe complete SSE sources frames without changing or buffering delivery.
// Malformed/oversized frames affect only registration, never the response body.
export function createSourceObserver(onSources) {
  const frame = Buffer.allocUnsafe(MAX_FRAME_BYTES)
  const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true })
  let length = 0, bytes = 0, oversized = false, lineHasBytes = false, skipLf = false
  let beginning = true, prefix = [], disabled = false

  function registerFrame() {
    if (oversized || !length) return
    try {
      let event = ''
      const data = []
      for (const line of decoder.decode(frame.subarray(0, length)).split('\n')) {
        if (!line || line.startsWith(':')) continue
        const colon = line.indexOf(':')
        const field = colon < 0 ? line : line.slice(0, colon)
        let value = colon < 0 ? '' : line.slice(colon + 1)
        if (value.startsWith(' ')) value = value.slice(1)
        if (field === 'event') event = value
        if (field === 'data') data.push(value)
      }
      if (!data.length || !['', 'message', 'sources'].includes(event)) return
      const payload = JSON.parse(data.join('\n'))
      const sources = event === 'sources' ? payload : payload?.type === 'sources' ? payload.data : null
      if (!Array.isArray(sources)) return
      const found = []
      for (const source of sources.slice(0, 20)) {
        const id = source?.document_id
        if (typeof id !== 'string' || id.length !== 36 || !UUID.test(id)) continue
        found.push({ documentId: id.toLowerCase(), title: typeof source.document_title === 'string' ? source.document_title.slice(0, 256) : '' })
      }
      if (found.length) {
        const result = onSources(found)
        if (result && typeof result.catch === 'function') result.catch(() => {})
      }
    } catch { /* An observer failure must not interrupt or modify the SSE stream. */ }
  }

  function countByte() {
    if (oversized) return
    bytes++
    if (bytes > MAX_FRAME_BYTES) { oversized = true; length = 0 }
  }

  function consume(byte) {
    if (skipLf) {
      skipLf = false
      if (byte === 10) {
        if (bytes) countByte()
        return
      }
    }
    countByte()
    if (byte === 13 || byte === 10) {
      if (!lineHasBytes) {
        registerFrame()
        length = 0; bytes = 0; oversized = false
      } else if (!oversized) frame[length++] = 10
      lineHasBytes = false
      skipLf = byte === 13
    } else {
      lineHasBytes = true
      if (!oversized) frame[length++] = byte
    }
  }

  return new Transform({
    transform(chunk, encoding, callback) {
      if (!disabled) {
        try {
          for (const byte of chunk) {
            if (beginning) {
              prefix.push(byte)
              if (byte === BOM[prefix.length - 1] && prefix.length < BOM.length) continue
              beginning = false
              if (prefix.length !== BOM.length || !prefix.every((value, index) => value === BOM[index])) prefix.forEach(consume)
              prefix = []
            } else consume(byte)
          }
        } catch { disabled = true }
      }
      callback(null, chunk)
    },
  })
}
