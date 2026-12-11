import type { SseEvent } from 'chat-sdk/types/sse'

export function parseSseChunk(
  chunk: string,
  buffer: string
): {
  events: SseEvent[]
  buffer: string
} {
  const raw = buffer + chunk
  const parts = raw.split('\n\n')
  const pending = parts.pop() ?? ''

  const events: SseEvent[] = parts
    .map((block) => {
      let id: string | undefined
      let event = 'message'
      let data = ''

      for (const line of block.split('\n')) {
        if (line.startsWith('id:')) id = line.slice(3).trim()
        if (line.startsWith('event:')) event = line.slice(6).trim()
        if (line.startsWith('data:')) data = line.slice(5).trim()
      }
      return { id, event, data }
    })
    .filter((e) => e.data.length > 0)

  return { events, buffer: pending }
}
