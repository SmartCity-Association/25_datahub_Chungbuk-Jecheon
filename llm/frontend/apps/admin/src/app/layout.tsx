import React from 'react'

import { Toaster } from 'sonner'

import { APP_TITLE } from '@/shared/constants/app-meta'
import { QueryProvider } from '@/shared/lib/query-client'

import type { Metadata } from 'next'

// @ts-ignore
import '@/styles/globals.css'

export const metadata: Metadata = {
  title: `${APP_TITLE} · Admin Console`,
  description: 'RAG 챗봇 관리자 콘솔',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body className="antialiased">
        <QueryProvider>
          {children}
        </QueryProvider>
        <Toaster position="top-center" richColors />
      </body>
    </html>
  )
}
