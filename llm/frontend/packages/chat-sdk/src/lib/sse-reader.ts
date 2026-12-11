import type { ChatThreadAction } from 'chat-sdk/hooks/use-chat-thread-reducer'
import { ErrorCode } from 'chat-sdk/errors/error-code'
import { logger } from 'chat-sdk/logging'
import { parseSseChunk } from 'chat-sdk/utils/sse-util'

import type { createSseEventProcessor } from './sse-processor'

export async function readSseStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  decoder: TextDecoder,
  processEvents: ReturnType<typeof createSseEventProcessor>
) {
  let buffer = ''
  // eslint-disable-next-line no-constant-condition
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    const chunk = decoder.decode(value, { stream: true })
    const { events, buffer: nextBuffer } = parseSseChunk(chunk, buffer)
    buffer = nextBuffer
    processEvents(events)
  }
}

type FetchAndReadResumeStreamOpts = {
  url: string
  signal: AbortSignal
  reqId: string | null
  processEvents: ReturnType<typeof createSseEventProcessor>
  dispatchThreads: (action: ChatThreadAction) => void
  lastEventId?: string | null
  onGone?: () => void
}

export async function fetchAndReadResumeStream(opts: FetchAndReadResumeStreamOpts) {
  const { url, signal, reqId, processEvents, dispatchThreads, lastEventId, onGone } = opts
  const decoder = new TextDecoder()

  const res = await fetch(url, {
    signal,
    headers: lastEventId != null ? { 'Last-Event-ID': lastEventId } : undefined,
  })

  if (res.status === 410) {
    logger.warn('chat_stream_gone', { status: res.status })
    dispatchThreads({
      type: 'error',
      data: { req_id: reqId, error_code: ErrorCode.CHAT_STREAM_GONE },
    })
    onGone?.()
    return
  }
  if (!res.ok || !res.body) {
    logger.warn('chat_stream_resume_failed', { status: res.status })
    dispatchThreads({
      type: 'error',
      data: { req_id: reqId, error_code: ErrorCode.CHAT_STREAM_RESUME_FAILED },
    })
    return
  }

  await readSseStream(res.body.getReader(), decoder, processEvents)
}
