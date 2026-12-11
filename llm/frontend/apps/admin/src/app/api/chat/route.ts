import { randomUUID } from 'node:crypto'

import { NextRequest } from 'next/server'

import { createUIMessageStream, createUIMessageStreamResponse } from 'ai'

import { getChatApiUrl, jsonResponse, resolveAdminToken, unauthorizedResponse } from './shared'

export const runtime = 'nodejs'

async function createConversation(
  baseUrl: string,
  token: string,
  title: string,
  sessionType?: string
): Promise<string | null> {
  const res = await fetch(`${baseUrl}/conversations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ title, ...(sessionType ? { session_type: sessionType } : {}) }),
  })
  if (!res.ok) return null
  const data = await res.json().catch(() => null)
  return data?.id ?? null
}

/** useChat이 보내는 body(messages: UIMessage[])에서 마지막 user 텍스트를 추출한다. */
function extractLatestUserText(body: unknown): string {
  const messages = (body as { messages?: unknown })?.messages
  if (!Array.isArray(messages)) return ''
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    const msg = messages[i] as { role?: string; parts?: Array<{ type?: string; text?: string }> }
    if (msg?.role !== 'user') continue
    const text = (msg.parts ?? [])
      .filter((p) => p?.type === 'text' && typeof p.text === 'string')
      .map((p) => p.text)
      .join('')
    if (text) return text
  }
  return ''
}

type SseEvent = { event: string; data: string }

/** 하나의 SSE 블록(빈 줄로 구분)을 {event, data}로 파싱한다. */
function parseSseBlock(block: string): SseEvent | null {
  let event = 'message'
  const dataLines: string[] = []
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
  }
  if (dataLines.length === 0) return null
  return { event, data: dataLines.join('\n') }
}

/**
 * POST /api/chat
 *
 * useChat → 이 라우트 → chat-api SSE → AI SDK UI message stream 변환.
 * 멀티턴: body의 conversationId를 우선 사용하고, 없을 때만 새 대화를 생성한다(첫 턴).
 * 생성한 id는 `data-conversation-id` 파트로 클라이언트에 통지해 이후 턴에 재사용한다.
 * 토큰: 브라우저가 보낸 관리자 토큰(Authorization)을 그대로 chat-api로 전달한다.
 */
export async function POST(req: NextRequest) {
  const baseUrl = getChatApiUrl()
  if (!baseUrl) {
    return jsonResponse(500, 'CHAT_API_URL이 설정되지 않았습니다.')
  }

  const body = await req.json().catch(() => null)
  const content = extractLatestUserText(body)
  if (!content) {
    return jsonResponse(400, '사용자 메시지를 찾을 수 없습니다.')
  }

  const requestedConversationId =
    typeof (body as { conversationId?: unknown })?.conversationId === 'string'
      ? (body as { conversationId: string }).conversationId
      : null

  const sessionType =
    typeof (body as { session_type?: unknown })?.session_type === 'string'
      ? (body as { session_type: string }).session_type
      : undefined

  const token = resolveAdminToken(req)
  if (!token) {
    return unauthorizedResponse()
  }

  let conversationId = requestedConversationId
  let createdConversationId: string | null = null
  if (!conversationId) {
    conversationId = await createConversation(baseUrl, token, content.slice(0, 50), sessionType)
    if (!conversationId) {
      return jsonResponse(502, '대화 생성에 실패했습니다.')
    }
    createdConversationId = conversationId
  }

  let backendResponse: Response
  try {
    backendResponse = await fetch(`${baseUrl}/messages/${conversationId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({
        content,
        stream: true,
        // 워커가 RAG/NL2SQL/general 의도를 분류하도록 요청한다.
        is_rag: true,
        files: null,
      }),
    })
  } catch {
    return jsonResponse(502, 'chat-api 스트림 연결에 실패했습니다.')
  }

  if (!backendResponse.ok || !backendResponse.body) {
    return jsonResponse(backendResponse.status || 502, 'chat-api 스트림 응답이 유효하지 않습니다.')
  }

  const backendBody = backendResponse.body
  const activeConversationId = conversationId

  const stream = createUIMessageStream({
    execute: async ({ writer }) => {
      // 첫 턴에 생성한 대화 id를 클라이언트가 이후 턴에 재사용하도록 통지.
      if (createdConversationId) {
        writer.write({ type: 'data-conversation-id', data: activeConversationId })
      }

      const textId = randomUUID()
      let textStarted = false

      const ensureTextStarted = () => {
        if (!textStarted) {
          writer.write({ type: 'text-start', id: textId })
          textStarted = true
        }
      }

      const reader = backendBody.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let done = false
      // 부분 실패 안내는 한 번만 붙인다. error는 스트림당 여러 번 올 수 있다.
      let errorNoticed = false

      try {
        while (!done) {
          const { value, done: readerDone } = await reader.read()
          if (readerDone) break
          buffer += decoder.decode(value, { stream: true })

          let boundary = buffer.indexOf('\n\n')
          while (boundary !== -1) {
            const rawBlock = buffer.slice(0, boundary)
            buffer = buffer.slice(boundary + 2)
            boundary = buffer.indexOf('\n\n')

            const parsed = parseSseBlock(rawBlock)
            if (!parsed) continue

            if (parsed.event === 'done') {
              done = true
              break
            }
            // chat-api는 error를 종료 신호로 쓰지 않는다. rich_response 정규화 실패처럼
            // 부분 실패를 알린 뒤 스트리밍을 이어가고, 종료는 항상 done으로 온다
            // (backend `stream_relay.py`의 _TERMINAL_TYPES = ("done",)).
            // 여기서 끊으면 뒤따라올 본문·sources·follow_up이 통째로 잘린다.
            if (parsed.event === 'error') {
              if (!errorNoticed) {
                errorNoticed = true
                ensureTextStarted()
                writer.write({ type: 'text-delta', id: textId, delta: '\n[스트림 오류]' })
              }
              continue
            }
            if (parsed.event !== 'message') continue

            let payload: { type?: string; data?: unknown }
            try {
              payload = JSON.parse(parsed.data)
            } catch {
              continue
            }

            switch (payload.type) {
              case 'token':
                ensureTextStarted()
                writer.write({ type: 'text-delta', id: textId, delta: String(payload.data ?? '') })
                break
              case 'sources':
                writer.write({ type: 'data-sources', data: payload.data })
                break
              case 'metadata': {
                const messageId = (payload.data as { message_id?: unknown })?.message_id
                if (typeof messageId === 'string') {
                  writer.write({ type: 'data-message-id', data: messageId })
                }
                break
              }
              case 'follow_up':
              case 'follow_up_questions':
                writer.write({ type: 'data-follow-up', data: payload.data })
                break
              case 'rich_response':
                // 버튼·카드·리스트 블록. 패널이 fallback_text와 함께 렌더한다.
                writer.write({ type: 'data-rich-response', data: payload.data })
                break
              default:
                break
            }
          }
        }
      } finally {
        // done 이벤트로 루프를 먼저 빠져나가도 upstream 스트림은 열려 있다.
        // 명시적으로 닫지 않으면 chat-api 쪽 연결이 소비되지 않은 채 남는다.
        await reader.cancel().catch(() => undefined)
      }

      if (textStarted) {
        writer.write({ type: 'text-end', id: textId })
      }
    },
    onError: () => 'chat-api 스트림 처리 중 오류가 발생했습니다.',
  })

  // 중간 프록시(nginx 등)가 SSE를 모아 한 번에 내보내면 토큰 단위 렌더가 안 보인다.
  // 버퍼링·변환을 끄도록 명시한다(chat-api SSE 경로와 동일한 처리).
  return createUIMessageStreamResponse({
    stream,
    headers: {
      'Cache-Control': 'no-cache, no-transform',
      'X-Accel-Buffering': 'no',
    },
  })
}
