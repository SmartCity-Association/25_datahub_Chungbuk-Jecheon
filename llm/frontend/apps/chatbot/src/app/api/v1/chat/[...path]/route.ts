import { NextRequest } from 'next/server'

import { getChatApiUrl } from 'chat-sdk/http/chat-api-url'
import { ErrorCode, getErrorMessage } from '@/shared/errors'

export const runtime = 'nodejs'

async function proxyRequest(req: NextRequest, segments: string[]): Promise<Response> {
  const backendUrl = getChatApiUrl()
  if (!backendUrl) {
    return new Response(
      JSON.stringify({
        error: getErrorMessage(ErrorCode.CHAT_SERVER_UNAVAILABLE).description,
        error_code: ErrorCode.CHAT_SERVER_UNAVAILABLE,
      }),
      {
        status: 500,
        headers: { 'Content-Type': 'application/json' },
      }
    )
  }

  const authHeader = req.headers.get('Authorization') ?? ''

  const path = segments.join('/')
  const search = req.nextUrl.search
  const targetUrl = `${backendUrl}/${path}${search}`

  const originalContentType = req.headers.get('content-type') ?? ''
  const isMultipart = originalContentType.startsWith('multipart/')

  const headers: Record<string, string> = {
    ...(authHeader ? { Authorization: authHeader } : {}),
    // multipart 요청은 Content-Type(boundary 포함)을 원본 그대로 전달
    // JSON 등 그 외 요청은 application/json 고정
    'Content-Type': isMultipart ? originalContentType : 'application/json',
  }

  const hasBody = req.method !== 'GET' && req.method !== 'HEAD'

  let backendResponse: Response
  try {
    const fetchInit: RequestInit = {
      method: req.method,
      headers,
      redirect: 'manual',
    }
    if (hasBody) {
      // multipart는 binary 손상 방지를 위해 arrayBuffer로 읽음
      fetchInit.body = isMultipart ? await req.arrayBuffer() : await req.text()
    }

    backendResponse = await fetch(targetUrl, {
      ...fetchInit,
    })
  } catch {
    return new Response(
      JSON.stringify({
        error: getErrorMessage(ErrorCode.CHAT_SERVER_UNAVAILABLE).description,
        error_code: ErrorCode.CHAT_SERVER_UNAVAILABLE,
      }),
      {
        status: 502,
        headers: { 'Content-Type': 'application/json' },
      }
    )
  }

  const responseHeaders = new Headers()
  const contentType = backendResponse.headers.get('Content-Type')
  const contentDisposition = backendResponse.headers.get('Content-Disposition')
  if (contentType) responseHeaders.set('Content-Type', contentType)
  if (contentDisposition) responseHeaders.set('Content-Disposition', contentDisposition)

  // 204 (No Content) 등의 상태 코드는 body가 반드시 null이어야 합니다.
  if (
    backendResponse.status === 204 ||
    backendResponse.status === 205 ||
    backendResponse.status === 304
  ) {
    return new Response(null, {
      status: backendResponse.status,
      headers: responseHeaders,
    })
  }

  const body = await backendResponse.arrayBuffer()
  return new Response(body, {
    status: backendResponse.status,
    headers: responseHeaders,
  })
}

export async function GET(req: NextRequest, { params }: { params: { path: string[] } }) {
  return proxyRequest(req, params.path)
}

export async function POST(req: NextRequest, { params }: { params: { path: string[] } }) {
  return proxyRequest(req, params.path)
}

export async function PUT(req: NextRequest, { params }: { params: { path: string[] } }) {
  return proxyRequest(req, params.path)
}

export async function PATCH(req: NextRequest, { params }: { params: { path: string[] } }) {
  return proxyRequest(req, params.path)
}

export async function DELETE(req: NextRequest, { params }: { params: { path: string[] } }) {
  return proxyRequest(req, params.path)
}
