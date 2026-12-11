import React from 'react'

import { Inter } from 'next/font/google'

import { APP_TITLE } from 'chat-sdk/constants/app-meta'
import { QueryProvider } from '@/shared/providers/query-provider'

import type { Metadata, Viewport } from 'next'

import '@/styles/globals.css'
import 'pretendard/dist/web/variable/pretendardvariable.css'

const inter = Inter({ subsets: ['latin'] })

export const metadata: Metadata = {
  title: APP_TITLE,
  description: 'LLM/RAG 기반 챗봇 UI',
}

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  maximumScale: 1,
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body className={`${inter.className} antialiased`}>
        <QueryProvider>{children}</QueryProvider>
      </body>
    </html>
  )
}
