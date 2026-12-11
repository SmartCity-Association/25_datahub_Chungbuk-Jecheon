'use client'

import React from 'react'

import { QueryClientProvider } from '@tanstack/react-query'

import '@/shared/config/chat-sdk-bootstrap'
import { queryClient } from '@/shared/lib/query-client'

export function QueryProvider({ children }: { children: React.ReactNode }) {
  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
}
